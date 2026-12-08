"""Giao diện dùng chung cho Lỗ mở Cầu thang / Thang máy, Động đất TCVN 9386 và Dao động bước chân Sàn Deck (Nhà phố Thép)."""

from __future__ import annotations

from typing import Any, Dict

import pandas as pd
import streamlit as st

_GROUND_TYPES = ["A", "B", "C", "D", "E"]
_VIB_MODES = [
    "Nhà ở / Văn phòng (0.5%g)",
    "Thương mại / Sảnh (1.5%g)",
    "Hội trường / Nhịp điệu (5.0%g)",
]
_ELEV_CAPS = [350, 450, 630]


def render_townhouse_openings_inputs(cfg: Any, ver: int) -> None:
    """Khu vực khai báo lỗ mở Cầu thang & Hố Thang máy tại Bước 1 Nhà phố Khung thép."""
    with st.expander("🪜 Lỗ mở Cầu thang & Hố Thang máy Khung thép (trừ BOQ Deck & tính dầm viền)", expanded=False):
        c1, c2 = st.columns(2)
        cfg.stair_opening_enabled = bool(
            c1.checkbox(
                "Có lỗ mở cầu thang xuyên tầng",
                value=bool(getattr(cfg, "stair_opening_enabled", False)),
                key=f"st_stair_on_{ver}",
                help="Bật để trừ diện tích tôn sàn Deck/bê tông và tự động tính dầm viền lỗ mở cầu thang.",
            )
        )
        cfg.elevator_enabled = bool(
            c2.checkbox(
                "Có hố thang máy gia đình khung thép SHS",
                value=bool(getattr(cfg, "elevator_enabled", False)),
                key=f"st_elev_on_{ver}",
                help="Bật để trừ diện tích lỗ mở hố thang, tính khung trụ SHS150×6 và tải trọng truyền xuống hố PIT.",
            )
        )
        if cfg.stair_opening_enabled:
            s1, s2 = st.columns(2)
            cfg.stair_opening_lx_m = float(
                s1.number_input(
                    "Rộng lỗ mở cầu thang Lx (m)",
                    1.0, 4.5, float(getattr(cfg, "stair_opening_lx_m", 2.4)), 0.1,
                    key=f"st_stair_lx_{ver}",
                    help="Kích thước thông thủy lỗ mở cầu thang theo phương ngang X.",
                )
            )
            cfg.stair_opening_ly_m = float(
                s2.number_input(
                    "Dài lỗ mở cầu thang Ly (m)",
                    1.5, 6.0, float(getattr(cfg, "stair_opening_ly_m", 3.2)), 0.1,
                    key=f"st_stair_ly_{ver}",
                    help="Kích thước thông thủy lỗ mở cầu thang theo phương dọc Y.",
                )
            )
        if cfg.elevator_enabled:
            e1, e2, e3 = st.columns(3)
            cfg.elevator_shaft_lx_m = float(
                e1.number_input(
                    "Rộng hố thang máy Lx (m)",
                    1.2, 2.6, float(getattr(cfg, "elevator_shaft_lx_m", 1.6)), 0.1,
                    key=f"st_elev_lx_{ver}",
                    help="Kích thước phủ bì hố thang máy gia đình theo phương X.",
                )
            )
            cfg.elevator_shaft_ly_m = float(
                e2.number_input(
                    "Sâu hố thang máy Ly (m)",
                    1.2, 2.6, float(getattr(cfg, "elevator_shaft_ly_m", 1.6)), 0.1,
                    key=f"st_elev_ly_{ver}",
                    help="Kích thước phủ bì hố thang máy gia đình theo phương Y.",
                )
            )
            cur_cap = int(getattr(cfg, "elevator_capacity_kg", 450) or 450)
            cfg.elevator_capacity_kg = int(
                e3.selectbox(
                    "Tải trọng thang máy (kg)",
                    _ELEV_CAPS,
                    index=_ELEV_CAPS.index(cur_cap) if cur_cap in _ELEV_CAPS else 1,
                    key=f"st_elev_cap_{ver}",
                    help="Tải trọng định mức thang máy (350–630 kg) để tính phản lực động xuống hố PIT.",
                )
            )


def render_townhouse_seismic_vib_inputs(cfg: Any, ver: int) -> None:
    """Khu vực cấu hình Động đất TCVN 9386:2012 & Dao động bước chân Sàn Deck tại Bước 2 Nhà phố Khung thép."""
    with st.expander("🌍 Cấu hình Động đất (TCVN 9386:2012) & Dao động bước chân Sàn Deck (AISC DG11)", expanded=False):
        r1 = st.columns(4)
        cfg.seismic_enabled = bool(
            r1[0].checkbox(
                "Bật kiểm tra Động đất",
                value=bool(getattr(cfg, "seismic_enabled", True)),
                key=f"st_seis_on_{ver}",
                help="Tính lực cắt đáy động đất 2 phương theo TCVN 9386:2012 và đối chiếu trực tiếp với tải gió.",
            )
        )
        cfg.seismic_ag_g = float(
            r1[1].number_input(
                "Gia tốc nền ag/g",
                0.02, 0.30, float(getattr(cfg, "seismic_ag_g", 0.08)), 0.01,
                key=f"st_seis_ag_{ver}",
                help="Đỉnh gia tốc nền thiết kế ag/g theo Phụ lục H TCVN 9386:2012 (TP.HCM ~0.07–0.08g, Hà Nội ~0.10–0.12g).",
            )
        )
        cur_gt = str(getattr(cfg, "seismic_ground_type", "D") or "D")
        cfg.seismic_ground_type = str(
            r1[2].selectbox(
                "Loại nền đất (Bảng 3.1)",
                _GROUND_TYPES,
                index=_GROUND_TYPES.index(cur_gt) if cur_gt in _GROUND_TYPES else 3,
                key=f"st_seis_gt_{ver}",
                help="Phân loại nền đất A (đá) đến D/E (đất sét yếu/bùn) theo TCVN 9386:2012.",
            )
        )
        cfg.seismic_q_factor = float(
            r1[3].number_input(
                "Hệ số ứng xử q (Khung thép)",
                1.5, 6.5, float(getattr(cfg, "seismic_q_factor", 4.0)), 0.5,
                key=f"st_seis_q_{ver}",
                help="Hệ số ứng xử q của khung thép chịu mô-men (DCM = 4.0 theo TCVN 9386:2012 Bảng 6.2).",
            )
        )

        r2 = st.columns(2)
        cur_vm = str(getattr(cfg, "floor_usage_vib", _VIB_MODES[0]) or _VIB_MODES[0])
        cfg.floor_usage_vib = str(
            r2[0].selectbox(
                "Tiêu chuẩn dao động bước chân Sàn Deck",
                _VIB_MODES,
                index=_VIB_MODES.index(cur_vm) if cur_vm in _VIB_MODES else 0,
                key=f"st_vib_mode_{ver}",
                help="Ngưỡng gia tốc đỉnh bước chân a_p/g theo AISC Design Guide 11 / SCI P354.",
            )
        )
        cfg.floor_damping_beta = float(
            r2[1].number_input(
                "Tỷ số cản nhớt hệ sàn β",
                0.015, 0.060, float(getattr(cfg, "floor_damping_beta", 0.03)), 0.005,
                format="%.3f",
                key=f"st_vib_beta_{ver}",
                help="0.02 cho sàn trống không vách; 0.03 cho sàn nhà ở/văn phòng có vách ngăn & trần treo; 0.05 khi có nhiều vách cứng.",
            )
        )


def render_townhouse_seismic_vib_results(des: Dict[str, Any]) -> None:
    """Hiển thị kết quả Dao động bước chân Sàn Deck, Động đất TCVN 9386 & Lỗ mở tại Bước 4 Nhà phố Khung thép."""
    vib = des.get("footfall_vibration") or {}
    seis = des.get("seismic") or {}
    opn = des.get("openings") or {}
    if not vib and not seis:
        return

    st.markdown("**4.4. Kiểm tra Dao động bước chân Sàn Deck (AISC DG11 / SCI P354), Động đất (TCVN 9386) & Lỗ mở:**")
    c1, c2, c3, c4 = st.columns(4)
    if vib:
        c1.metric("Tần số sàn f_n", f"{vib['fn_Hz']:.2f} Hz", "≥ 4.0 Hz" if vib["freq_ok"] else "< 4.0 Hz")
        c2.metric("Gia tốc bước chân a_p/g", f"{vib['ap_over_g_pct']:.3f}%", f"{vib['status']} (GH {vib['limit_pct_g']:.2f}%)")
    if seis:
        sx, sy = seis["X"], seis["Y"]
        c3.metric("Động đất Fb_X / Gió X", f"{sx['Fb_kN']:.1f} kN", f"{sx['governing_lateral']} chi phối")
        c4.metric("Động đất Fb_Y / Gió Y", f"{sy['Fb_kN']:.1f} kN", f"{sy['governing_lateral']} chi phối")

    if vib:
        if vib["ok"]:
            st.success(f"✅ Dao động bước chân Sàn Deck: {vib['note']}")
        else:
            st.warning(f"⚠️ {vib['note']}")

    if seis and seis.get("enabled"):
        sx, sy = seis["X"], seis["Y"]
        st.dataframe(
            pd.DataFrame([
                {
                    "Phương": "X (Mặt hông)",
                    "T1 (s)": sx["T1_s"],
                    "Sd(T1) (m/s²)": sx["Sd_m_s2"],
                    "Lực cắt ĐĐ Fb (kN)": sx["Fb_kN"],
                    "Lực cắt Gió Vw (kN)": sx["V_wind_d_kN"],
                    "Tải ngang chi phối": sx["governing_lateral"],
                    "Lệch tầng d_r·ν/h": f"{sx['max_drift_ratio']:.5f} / 0.0075",
                    "P-Δ θ_E": sx["max_theta"],
                    "KL": "ĐẠT" if sx["ok"] else "KHÔNG ĐẠT",
                },
                {
                    "Phương": "Y (Mặt tiền)",
                    "T1 (s)": sy["T1_s"],
                    "Sd(T1) (m/s²)": sy["Sd_m_s2"],
                    "Lực cắt ĐĐ Fb (kN)": sy["Fb_kN"],
                    "Lực cắt Gió Vw (kN)": sy["V_wind_d_kN"],
                    "Tải ngang chi phối": sy["governing_lateral"],
                    "Lệch tầng d_r·ν/h": f"{sy['max_drift_ratio']:.5f} / 0.0075",
                    "P-Δ θ_E": sy["max_theta"],
                    "KL": "ĐẠT" if sy["ok"] else "KHÔNG ĐẠT",
                },
            ]),
            width="stretch",
            hide_index=True,
        )

    if opn and opn.get("enabled"):
        st.info(
            f"🪜 **Lỗ mở Cầu thang / Thang máy ({opn['status']}):** Tỷ lệ lỗ mở **{opn['opening_ratio_pct']}%** (≤ 25% sàn cứng) • "
            f"Dầm viền **{opn['trimmer_profile']}** (D/C={opn['trimmer_dc']:.2f}) • "
            f"Trừ BOQ **{opn['deduct_deck_m2']:.1f} m²** tôn Deck & **{opn['deduct_conc_m3']:.2f} m³** bê tông • "
            f"Cộng thêm **{opn['extra_steel_kg']:,.1f} kg** thép viền/khung hố thang"
            + (f" • Tải hố PIT **{opn['elevator_pit_load_kN']:.1f} kN**." if opn["elevator_enabled"] else ".")
        )
