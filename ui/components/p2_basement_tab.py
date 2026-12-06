"""
ui/components/p2_basement_tab.py
Sub-tab 5 của Bước 2: Tải trọng Tầng hầm (Áp lực Đất – Nước ngang vách & Chống đẩy nổi).

Quy tắc SSOT:
- Hình học chính của Tầng hầm (Bật/tắt, Bán hầm/Hầm chìm, H_thông thủy, Sâu chôn, Dày vách/đáy)
  khai báo duy nhất tại Bước 1 → Tab 1 (Thông tin dự án).
- Ram dốc (hình học) tinh chỉnh tại Bước 1 → Tab 5 (Phần ngầm).
- Toàn bộ Tải trọng, Áp lực đất–nước (q_sur, φ, MNN) và Chống đẩy nổi (cọc neo / van giảm áp)
  nằm tập trung tại tab này (Bước 2) và tự đồng bộ trực tiếp sang Bước 3–4.
"""

from __future__ import annotations

from typing import Any, Dict, List

import plotly.graph_objects as go
import streamlit as st

from models.project_model import ProjectInfo
from ui.components.p2_load_helpers import _PLOTLY_CFG, _fragment, _get_cached_load_transfer_report
from ui.components.p2_pro_widgets import calc_basement_earth_water_summary
from ui.ui_helpers import render_zone_header


def plot_basement_lateral_pressure_diagram(info: ProjectInfo, bm_sum: Dict[str, Any]) -> go.Figure:
    """Vẽ biểu đồ phân bố áp lực ngang Đất e(z), Nước p_w(z) và Tổng áp lực theo chiều sâu vách hầm."""
    bm = info.basement
    h_buried = max(0.8, float(bm_sum.get("h_buried_m", 1.6) or 1.6))
    ke = float(bm_sum.get("Ke", 0.5) or 0.5)
    q_sur = max(0.0, float(getattr(bm, "surcharge_q_kPa", 10.0) or 10.0))
    gamma_soil = max(15.0, float(getattr(info.soil, "soil_gamma_avg_kN_m3", 18.5) or 18.5))
    gamma_w = 9.81
    gamma_sub = max(8.0, gamma_soil - gamma_w)

    wt_cfg = float(getattr(bm, "water_table_depth_m", -1.0))
    wt_m = wt_cfg if wt_cfg >= 0.0 else float(getattr(info.soil, "groundwater_depth_m", 3.0) or 3.0)
    wt_m = max(0.0, wt_m)

    z_pts: List[float] = [0.0]
    if 0.0 < wt_m < h_buried:
        z_pts.append(round(wt_m, 3))
    z_pts.append(round(h_buried, 3))

    e_vals: List[float] = []
    pw_vals: List[float] = []
    tot_vals: List[float] = []
    for z in z_pts:
        z_dry = min(z, wt_m)
        z_sub = max(0.0, z - wt_m)
        ez = round(ke * (gamma_soil * z_dry + gamma_sub * z_sub + q_sur), 2)
        pw = round(gamma_w * z_sub, 2)
        e_vals.append(ez)
        pw_vals.append(pw)
        tot_vals.append(round(ez + pw, 2))

    y_vals = [-z for z in z_pts]
    fig = go.Figure()

    # Áp lực đất e(z)
    fig.add_trace(
        go.Scatter(
            x=[0.0] + e_vals + [0.0],
            y=[y_vals[0]] + y_vals + [y_vals[-1]],
            fill="toself",
            fillcolor="rgba(245, 158, 11, 0.22)",
            line=dict(color="#F59E0B", width=2.2),
            name="Áp lực đất e(z) [kPa]",
            hovertemplate="Độ sâu z=%{y:.2f} m<br>e(z)=%{x:.1f} kPa<extra></extra>",
        )
    )

    # Áp lực nước thủy tĩnh p_w(z)
    if max(pw_vals) > 0.05:
        fig.add_trace(
            go.Scatter(
                x=[0.0] + pw_vals + [0.0],
                y=[y_vals[0]] + y_vals + [y_vals[-1]],
                fill="toself",
                fillcolor="rgba(56, 189, 248, 0.22)",
                line=dict(color="#38BDF8", width=2.0, dash="dash"),
                name="Áp lực nước p_w(z) [kPa]",
                hovertemplate="Độ sâu z=%{y:.2f} m<br>p_w(z)=%{x:.1f} kPa<extra></extra>",
            )
        )

    from ui.ui_theme_css import is_light_theme

    dark_bg = bool(st.session_state.get("plan_dark_bg", not is_light_theme()))
    bg_c = "#0f172a" if dark_bg else "#ffffff"
    fg_c = "#E2E8F0" if dark_bg else "#0F172A"
    grid_c = "rgba(148,163,184,0.18)" if dark_bg else "rgba(15,23,42,0.12)"
    zero_c = "rgba(148,163,184,0.50)" if dark_bg else "rgba(15,23,42,0.35)"
    tot_txt_c = "#FCA5A5" if dark_bg else "#B91C1C"
    mnn_c = "#38BDF8" if dark_bg else "#0284C7"

    # Tổng áp lực ngang e(z) + p_w(z)
    fig.add_trace(
        go.Scatter(
            x=tot_vals,
            y=y_vals,
            mode="lines+markers+text",
            line=dict(color="#EF4444", width=2.8),
            marker=dict(size=7, color="#EF4444"),
            text=[f"{v:.1f} kPa" for v in tot_vals],
            textposition="middle right",
            textfont=dict(size=11, color=tot_txt_c),
            name="Tổng áp lực ngang [kPa]",
            hovertemplate="Độ sâu z=%{y:.2f} m<br>Tổng=%{x:.1f} kPa<extra></extra>",
        )
    )

    # Đường mực nước ngầm (nếu nằm trong chiều sâu chôn hầm)
    max_p = max(max(tot_vals), 15.0)
    if wt_m <= h_buried + 0.05:
        fig.add_hline(
            y=-wt_m,
            line_dash="dot",
            line_color=mnn_c,
            annotation_text=f"MNN (-{wt_m:.2f} m)",
            annotation_position="top right",
            annotation_font_color=mnn_c,
        )

    fig.update_layout(
        title=dict(
            text=f"Biểu đồ Áp lực ngang Đất – Nước lên Vách hầm (H_chôn = {h_buried:.2f} m)",
            font=dict(size=13, color=fg_c),
        ),
        xaxis=dict(
            title="Áp lực ngang tiêu chuẩn (kPa)",
            range=[0.0, max_p * 1.28],
            gridcolor=grid_c,
            zerolinecolor=zero_c,
            tickfont=dict(color=fg_c),
            title_font=dict(color=fg_c),
        ),
        yaxis=dict(
            title="Độ sâu từ mặt đất tự nhiên z (m)",
            range=[-(h_buried + 0.35), 0.25],
            gridcolor=grid_c,
            zerolinecolor=zero_c,
            tickfont=dict(color=fg_c),
            title_font=dict(color=fg_c),
        ),
        height=390,
        margin=dict(l=55, r=30, t=48, b=45),
        paper_bgcolor=bg_c,
        plot_bgcolor=bg_c,
        font=dict(color=fg_c),
        legend=dict(orientation="h", yanchor="bottom", y=-0.24, x=0.0, font=dict(color=fg_c)),
    )
    return fig


@_fragment
def _render_basement_loads_fragment(info: ProjectInfo, ver: int, layers: List[Any]) -> None:
    """Giao diện Sub-tab 5 (Bước 2): Tải trọng & Áp lực Đất–Nước, Chống đẩy nổi Tầng hầm."""
    render_zone_header(
        "5. Tải trọng Tầng hầm — Áp lực Đất, Nước ngầm & Chống đẩy nổi (TCVN 9362 & 5574)",
        "mixed",
        "Đồng bộ hình học & Địa chất từ Bước 1 • Tính áp lực ngang vách hầm & hệ số an toàn chống đẩy nổi bản đáy",
    )

    bm = getattr(info, "basement", None)
    soil = getattr(info, "soil", None)
    if bm is None or not bool(getattr(bm, "enabled", False)):
        st.info(
            "🏢 **Công trình hiện chưa bật Tầng hầm / Bán hầm.** "
            "Không phát sinh áp lực đất–nước ngang vách hầm hay lực đẩy nổi đáy hầm. "
            "Nếu muốn bổ sung Tầng hầm, bật tại **Bước 1 → Tab 1. Thông tin dự án**; "
            "ngược lại, nhấn **Xác nhận Tải trọng Hầm** bên dưới để sang **Sơ đồ Truyền tải**."
        )
        return

    _mode_lbl = "Bán hầm (nổi 1 phần)" if str(bm.mode) == "ban_ham" else "Tầng hầm chìm hoàn toàn"
    _above_m = 0.0 if bm.mode == "ham_chim" else max(0.0, float(bm.clear_height_m) - float(bm.buried_depth_m))
    _area_bm = max(1.0, float(info.grid.total_width_m) * float(info.grid.total_length_m))
    _gamma_soil = float(getattr(soil, "soil_gamma_avg_kN_m3", 18.5) or 18.5) if soil is not None else 18.5
    _sync_zw = float(getattr(soil, "groundwater_depth_m", 3.0) or 3.0) if soil is not None else 3.0

    st.info(
        f"📌 **Đồng bộ SSOT từ Bước 1 (Chỉ đọc):** **{_mode_lbl}** • "
        f"Thông thủy **{float(bm.clear_height_m):.2f} m** • Chôn đất **-{float(bm.buried_depth_m):.2f} m** "
        f"(nổi **+{_above_m:.2f} m**) • Vách **{int(bm.wall_thick_mm)} mm** • Bản đáy **{int(bm.bottom_slab_mm)} mm** • "
        f"Diện tích hầm **{_area_bm:.1f} m²** • γ_đất = **{_gamma_soil:.1f} kN/m³**."
    )

    col_in, col_vis = st.columns([1.05, 1.15], gap="medium")

    with col_in:
        with st.container(border=True):
            st.markdown("**🌍 Thông số Áp lực Đất & Nước ngầm (TCVN 9362:2012)**")
            c1, c2 = st.columns(2, gap="small")
            with c1:
                bm.surcharge_q_kPa = float(
                    st.number_input(
                        "✍️ Hoạt tải mặt đất ngoài q_sur (kPa)",
                        0.0,
                        30.0,
                        float(bm.surcharge_q_kPa or 10.0),
                        1.0,
                        key=f"sub_bm_q_{ver}",
                        help="Hoạt tải phân bố trên mặt đất kề ngoài vách hầm (kPa): vỉa hè/nhà kề lấy 5–10 kPa; đường xe cơ giới lấy 10–20 kPa.",
                    )
                )
            with c2:
                bm.soil_phi_deg = float(
                    st.number_input(
                        "✍️ Góc ma sát trong đất đắp φ (°)",
                        12.0,
                        38.0,
                        float(bm.soil_phi_deg or 24.0),
                        1.0,
                        key=f"sub_bm_phi_{ver}",
                        help="Góc ma sát trong φ (°) của đất sau lưng vách hầm dùng tính hệ số áp lực đất nghỉ K₀ và chủ động Kₐ (K_e = max(Kₐ, 0.85·K₀)).",
                    )
                )

            use_geo_zw = st.checkbox(
                f"✍️ Đồng bộ Mực nước ngầm theo Địa chất Tab 1 (-{_sync_zw:.2f} m)",
                value=(float(bm.water_table_depth_m) < 0.0),
                key=f"sub_bm_zw_auto_{ver}",
                help="Bật để tự động dùng đúng mực nước ngầm đã khai báo ở mục Địa chất (Tab 1); tắt nếu muốn ghi đè mực nước tính toán bất lợi nhất cho tổ hợp đẩy nổi (VD mùa mưa ngập).",
            )
            if use_geo_zw:
                bm.water_table_depth_m = -1.0
                _eff_zw = _sync_zw
            else:
                cur_zw = _sync_zw if float(bm.water_table_depth_m) < 0.0 else float(bm.water_table_depth_m)
                bm.water_table_depth_m = float(
                    st.number_input(
                        "✍️ Mực nước ngầm tính toán riêng cho Hầm (m)",
                        0.0,
                        15.0,
                        cur_zw,
                        0.2,
                        key=f"sub_bm_zw_{ver}",
                        help="Độ sâu mực nước ngầm tính từ mặt đất tự nhiên (m) áp dụng riêng cho tính áp lực nước ngang vách hầm & lực đẩy nổi bản đáy.",
                    )
                )
                _eff_zw = float(bm.water_table_depth_m)
            st.caption(f"💧 Mực nước ngầm đang áp dụng: **-{_eff_zw:.2f} m** (so với mặt đất tự nhiên ±0.00).")

        with st.container(border=True):
            st.markdown("**⚓ Giải pháp Chống đẩy nổi bản đáy (TCVN 5574 & 10304)**")
            up_opts = ["tu_trong_ket_cau", "coc_neo_chong_noi", "van_giam_ap"]
            up_cur = bm.anti_uplift_method if bm.anti_uplift_method in up_opts else "tu_trong_ket_cau"
            bm.anti_uplift_method = st.selectbox(
                "✍️ Phương án chống đẩy nổi (yêu cầu K_đn ≥ 1.15):",
                up_opts,
                index=up_opts.index(up_cur),
                format_func=lambda k: {
                    "tu_trong_ket_cau": "Tự trọng kết cấu + bản đáy dày",
                    "coc_neo_chong_noi": "Cọc neo chịu nhổ chống đẩy nổi",
                    "van_giam_ap": "Van giảm áp + bơm chìm",
                }[k],
                key=f"sub_bm_up_{ver}",
                help="Chọn giải pháp đảm bảo hệ số an toàn chống đẩy nổi K_đn ≥ 1.15: dùng tự trọng công trình, bổ sung cọc neo chịu kéo theo TCVN 10304:2025, hoặc bố trí van giảm áp.",
            )

            if bm.anti_uplift_method == "coc_neo_chong_noi":
                ac1, ac2 = st.columns(2, gap="small")
                with ac1:
                    bm.anchor_pile_count = int(
                        st.number_input(
                            "✍️ Số cọc neo chống nổi (0=tự động)",
                            0,
                            60,
                            int(bm.anchor_pile_count or 0),
                            1,
                            key=f"sub_bm_anc_{ver}",
                            help="Số lượng cọc neo chịu kéo chống đẩy nổi cho bản đáy hầm (nhập 0 để hệ thống tự tính theo lực đẩy nổi dư).",
                        )
                    )
                with ac2:
                    bm.anchor_pile_tension_kN = float(
                        st.number_input(
                            "✍️ Sức chịu nhổ 1 cọc (kN)",
                            40.0,
                            400.0,
                            float(bm.anchor_pile_tension_kN or 120.0),
                            10.0,
                            key=f"sub_bm_ant_{ver}",
                            help="Sức chịu kéo/nhổ thiết kế của 1 cọc neo (kN) theo TCVN 10304:2025.",
                        )
                    )

    # Tính tóm tắt áp lực & vẽ biểu đồ trực tiếp ở cột phải
    report = _get_cached_load_transfer_report(info, layers)
    total_dead_std = float(getattr(report, "total_source_std_kN", 0.0) or 0.0)
    bm_sum = calc_basement_earth_water_summary(info, total_dead_std_kN=total_dead_std)

    with col_vis:
        if bm_sum is not None:
            k1, k2 = st.columns(2, gap="small")
            k1.metric(
                "🤖 Áp lực đất đáy hầm e₀",
                f"{bm_sum['e0_bot_kPa']:.1f} kPa",
                f"K_e={bm_sum['Ke']:.3f} (K₀={bm_sum['K0']:.3f})",
            )
            k2.metric(
                "🤖 Áp lực nước đáy vách p_w",
                f"{bm_sum['pw_bot_kPa']:.1f} kPa",
                f"Cột nước đáy h_w={bm_sum['hw_m']:.2f} m",
            )
            k3, k4 = st.columns(2, gap="small")
            k3.metric(
                "🤖 Tổng lực đẩy nổi F_uplift",
                f"{bm_sum['uplift_kN']:,.1f} kN",
                f"Tổng G_tc={bm_sum['total_dead_std_kN']:,.1f} kN",
            )
            k4.metric(
                "🤖 Hệ số chống đẩy nổi K_đn",
                "Không ngập" if bm_sum["uplift_kN"] <= 0.1 else f"{bm_sum['fs_uplift']:.2f}",
                "✅ Đạt (≥ 1.15)" if bm_sum["ok"] else "⚠️ Cần cọc neo / van giảm áp",
            )

            fig_p = plot_basement_lateral_pressure_diagram(info, bm_sum)
            st.plotly_chart(
                fig_p,
                width="stretch",
                key=f"p2_bm_pressure_chart_{ver}_{bm_sum['e0_bot_kPa']}_{bm_sum['pw_bot_kPa']}",
                config=_PLOTLY_CFG,
            )

            if bm_sum["uplift_kN"] > 0.1 and not bm_sum["ok"]:
                st.warning(
                    f"⚠️ Hệ số chống đẩy nổi bằng tự trọng **K_đn = {bm_sum['fs_uplift']:.2f} < 1.15**. "
                    "Khuyến nghị chọn **Cọc neo chịu nhổ chống đẩy nổi** hoặc tăng bề dày bản đáy hầm."
                )
