"""Giao diện dùng chung cho Thiết kế Móng, Cổ móng & Đà kiềng của Khung Zamil và Nhà phố Khung thép."""

from __future__ import annotations

from typing import Any, Dict

import pandas as pd
import streamlit as st

_FND_TYPES = ["Móng đơn", "Móng cọc ép"]
_CONC_GRADES = ["B20", "B25", "B30", "B35"]
_REBAR_GRADES = ["CB300-V", "CB400-V", "CB500-V"]
_PILE_SECS = [200, 250, 300, 350]


def render_steel_foundation_controls(cfg: Any, key_prefix: str, ver: int) -> None:
    """Hiển thị khu vực nhập thông số Móng, Địa chất / Cọc, Cổ móng & Đà kiềng ngay tại Bước 5."""
    with st.expander("🏗️ Thông số Thiết kế Móng, Cổ móng & Đà kiềng (TCVN 9362 / 10304 / 5574)", expanded=False):
        r1 = st.columns(4)
        cur_ft = str(getattr(cfg, "foundation_type", "Móng đơn") or "Móng đơn")
        ft_idx = _FND_TYPES.index(cur_ft) if cur_ft in _FND_TYPES else 0
        cfg.foundation_type = r1[0].selectbox(
            "Phương án móng",
            _FND_TYPES,
            index=ft_idx,
            key=f"{key_prefix}_fnd_type_{ver}",
            help="Chọn loại móng liên thông trực tiếp từ bao phản lực chân cột 2D/3D (Móng đơn hoặc Móng cọc ép).",
        )
        cfg.foundation_Df_m = float(
            r1[1].number_input(
                "Chiều sâu chôn móng Df (m)",
                min_value=0.80,
                max_value=4.00,
                value=float(getattr(cfg, "foundation_Df_m", 1.50)),
                step=0.10,
                key=f"{key_prefix}_fnd_df_{ver}",
                help="Khoảng cách từ mặt đất tự nhiên / nền trệt xuống đáy móng; cần đủ sâu để ngàm hết chiều dài bu-lông neo.",
            )
        )
        cur_c = str(getattr(cfg, "foundation_concrete_grade", "B25") or "B25")
        cfg.foundation_concrete_grade = r1[2].selectbox(
            "Bê tông phần ngầm",
            _CONC_GRADES,
            index=_CONC_GRADES.index(cur_c) if cur_c in _CONC_GRADES else 1,
            key=f"{key_prefix}_fnd_conc_{ver}",
            help="Cấp độ bền bê tông dùng cho Móng/Đài cọc, Cổ móng và Đà kiềng (TCVN 5574:2018).",
        )
        cur_r = str(getattr(cfg, "foundation_rebar_grade", "CB400-V") or "CB400-V")
        cfg.foundation_rebar_grade = r1[3].selectbox(
            "Thép chủ phần ngầm",
            _REBAR_GRADES,
            index=_REBAR_GRADES.index(cur_r) if cur_r in _REBAR_GRADES else 1,
            key=f"{key_prefix}_fnd_rebar_{ver}",
            help="Mác cốt thép chịu lực chính cho vỉ móng, thép dọc cổ móng và đà kiềng.",
        )

        r2 = st.columns(4)
        if "cọc" in str(cfg.foundation_type).lower():
            cur_ps = int(getattr(cfg, "pile_section_mm", 250) or 250)
            cfg.pile_section_mm = int(
                r2[0].selectbox(
                    "Tiết diện cọc vuông (mm)",
                    _PILE_SECS,
                    index=_PILE_SECS.index(cur_ps) if cur_ps in _PILE_SECS else 1,
                    key=f"{key_prefix}_pile_sec_{ver}",
                    help="Kích thước cạnh cọc BTCT vuông ép/đóng (TCVN 10304:2014/2025).",
                )
            )
            cfg.pile_capacity_kN = float(
                r2[1].number_input(
                    "Sức chịu tải nén 1 cọc P_tk (kN)",
                    min_value=80.0,
                    max_value=1500.0,
                    value=float(getattr(cfg, "pile_capacity_kN", 350.0)),
                    step=25.0,
                    key=f"{key_prefix}_pile_cap_{ver}",
                    help="Sức chịu tải nén thiết kế tính toán của 1 cọc đơn từ hồ sơ khảo sát địa chất.",
                )
            )
            cfg.pile_length_m = float(
                r2[2].number_input(
                    "Chiều dài 1 cọc L_cọc (m)",
                    min_value=4.0,
                    max_value=45.0,
                    value=float(getattr(cfg, "pile_length_m", 12.0)),
                    step=1.0,
                    key=f"{key_prefix}_pile_len_{ver}",
                    help="Chiều dài thiết kế mỗi cọc dùng để bóc tổng số mét dài cọc trong BOQ.",
                )
            )
            cfg.pile_uplift_capacity_kN = float(
                r2[3].number_input(
                    "Sức chịu nhổ 1 cọc (kN)",
                    min_value=20.0,
                    max_value=500.0,
                    value=float(getattr(cfg, "pile_uplift_capacity_kN", 100.0)),
                    step=10.0,
                    key=f"{key_prefix}_pile_up_{ver}",
                    help="Khả năng chịu kéo/nhổ thiết kế của 1 cọc (đặc biệt quan trọng với gió bốc mái nhà xưởng & khung hẹp).",
                )
            )
        else:
            cfg.soil_R0_kPa = float(
                r2[0].number_input(
                    "Cường độ quy ước nền R0 (kPa)",
                    min_value=60.0,
                    max_value=450.0,
                    value=float(getattr(cfg, "soil_R0_kPa", 180.0)),
                    step=10.0,
                    key=f"{key_prefix}_soil_r0_{ver}",
                    help="Cường độ tính toán quy ước của lớp đất đặt đáy móng đơn theo TCVN 9362:2012.",
                )
            )
            cfg.pedestal_above_gl_m = float(
                r2[1].number_input(
                    "Cổ móng nổi trên ±0.000 (m)",
                    min_value=0.05,
                    max_value=1.00,
                    value=float(getattr(cfg, "pedestal_above_gl_m", 0.20)),
                    step=0.05,
                    key=f"{key_prefix}_ped_gl_{ver}",
                    help="Độ cao cổ móng bê tông nhô trên mặt nền để cách ẩm cho bản đế chân cột thép.",
                )
            )
            cfg.tie_beam_b_mm = int(
                r2[2].number_input(
                    "Bề rộng đà kiềng b (mm)",
                    min_value=200,
                    max_value=500,
                    value=int(getattr(cfg, "tie_beam_b_mm", 250)),
                    step=50,
                    key=f"{key_prefix}_tb_b_{ver}",
                    help="Bề rộng tiết diện đà kiềng giằng các cổ móng chịu lực xô ngang chân khung và đỡ tường bao.",
                )
            )
            cfg.tie_beam_h_mm = int(
                r2[3].number_input(
                    "Chiều cao đà kiềng h (mm)",
                    min_value=300,
                    max_value=800,
                    value=int(getattr(cfg, "tie_beam_h_mm", 400)),
                    step=50,
                    key=f"{key_prefix}_tb_h_{ver}",
                    help="Chiều cao tiết diện đà kiềng bê tông cốt thép nối giữa các cổ móng.",
                )
            )

        cfg.include_foundation_in_boq = bool(
            st.checkbox(
                "Cộng dồn khối lượng Móng, Cổ móng & Đà kiềng vào bảng BOQ & Khái toán Bước 5",
                value=bool(getattr(cfg, "include_foundation_in_boq", True)),
                key=f"{key_prefix}_fnd_in_boq_{ver}",
                help="Bật để cộng trực tiếp đào đất, bê tông lót, bê tông móng/cổ móng/đà kiềng, cốt thép và cọc vào BOQ tổng.",
            )
        )


def render_steel_foundation_results(fnd_res: Dict[str, Any]) -> None:
    """Hiển thị kết quả kiểm toán Móng, Cổ móng, Đà kiềng và khối lượng phần ngầm tại Bước 5."""
    if not fnd_res:
        return
    f = fnd_res["footing"]
    p = fnd_res["pedestal"]
    t = fnd_res["tie_beam"]
    q = fnd_res["quantities"]
    r = fnd_res["reactions"]

    st.markdown(
        f"#### 5.1b. Liên thông Thiết kế Móng, Cổ móng & Đà kiềng "
        f"(Nguồn nội lực **{fnd_res['force_source']}** • **{fnd_res['num_footings']} móng**)"
    )

    c1, c2, c3, c4 = st.columns(4)
    size_str = f"{f['L_m']:.2f}×{f['B_m']:.2f}×{f['H_m']:.2f} m"
    if f["pile_count"] > 0:
        size_str += f" ({f['pile_count']} cọc)"
    c1.metric(f"{fnd_res['foundation_type']}", size_str, fnd_res["status"])
    c2.metric("Cổ móng BTCT", f"{p['L_mm']}×{p['B_mm']} mm", f"Dư bản đế {p['baseplate_clearance_mm']:.0f} mm")
    c3.metric("Đà kiềng BTCT", f"{t['b_mm']}×{t['h_mm']} mm", f"D/C = {t['dc']:.2f}")
    c4.metric("BT & Thép phần ngầm", f"{q['concrete_total_m3']:.1f} m³", f"{q['rebar_total_kg']:,.0f} kg thép")

    if f["pile_count"] > 0:
        fnd_detail = (
            f"{f['pile_count']} cọc □{f['pile_section_mm']} L={f['pile_length_m']:.1f}m • "
            f"P_max={f['P_max_pile_kN']:.1f}/{f['P_allow_pile_group_kN']:.1f} kN • "
            f"Thép đài {f['rebar_x_label']} / {f['rebar_y_label']}"
        )
    else:
        fnd_detail = (
            f"p_tb={f['p_base_std_kPa']:.1f} / [R]={f['R0_allow_kPa']:.1f} kPa • "
            f"SF_nhổ={f['uplift_sf']:.2f} • Thép đáy {f['rebar_x_label']} / {f['rebar_y_label']}"
            + (f" • Thép trên {f['top_rebar_x_label']}" if f["top_rebar_x_label"] else "")
        )

    rows = [
        {
            "Cấu kiện phần ngầm": f"1. {fnd_res['foundation_type']} ({f['id']})",
            "Kích thước / Cấu tạo": f"{f['L_m']:.2f}×{f['B_m']:.2f}×{f['H_m']:.2f} m (Df={f['Df_m']:.2f} m)",
            "Nội lực / Thông số kiểm toán": f"N={r['N_comp_kN']:.1f} kN • N_nhổ={r['N_uplift_kN']:.1f} kN • V={r['V_res_kN']:.1f} kN • Mx/My={r['Mx_kNm']:.1f}/{r['My_kNm']:.1f} kN·m",
            "Bố trí thép & Ghi chú": fnd_detail,
            "Trạng thái": f["status"],
        },
        {
            "Cấu kiện phần ngầm": "2. Cổ móng BTCT & Neo bu-lông",
            "Kích thước / Cấu tạo": f"{p['L_mm']}×{p['B_mm']} mm • Cao H={p['H_m']:.2f} m",
            "Nội lực / Thông số kiểm toán": f"Ngàm neo yêu cầu {p['req_embed_mm']} mm / Thực có {p['avail_embed_mm']} mm • Dư biên {p['baseplate_clearance_mm']:.0f} mm",
            "Bố trí thép & Ghi chú": f"Thép dọc {p['rebar_label']} • Đai {p['stirrup_label']}",
            "Trạng thái": "ĐẠT" if p["ok"] else "KHÔNG ĐẠT",
        },
        {
            "Cấu kiện phần ngầm": "3. Đà kiềng giằng chân cột",
            "Kích thước / Cấu tạo": f"{t['b_mm']}×{t['h_mm']} mm • Tổng dài {fnd_res['tie_total_length_m']:.1f} md",
            "Nội lực / Thông số kiểm toán": f"Kéo/nén T={t['T_axial_kN']:.1f} kN • M={t['M_design_kNm']:.1f} kN·m • D/C={t['dc']:.3f}",
            "Bố trí thép & Ghi chú": t["rebar_label"],
            "Trạng thái": "ĐẠT" if t["ok"] else "KHÔNG ĐẠT",
        },
    ]
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    if fnd_res["issues"]:
        for msg in fnd_res["issues"]:
            st.error(f"⚠️ Phần ngầm: {msg}")
    else:
        st.success(
            f"✅ Hệ Móng – Cổ móng – Đà kiềng ĐẠT chuẩn (Đào đất {q['excavation_m3']:.1f} m³ • "
            f"BT lót {q['lean_concrete_m3']:.2f} m³ • BT kết cấu {q['concrete_total_m3']:.2f} m³ • "
            f"Cốt thép {q['rebar_total_kg']:,.1f} kg"
            + (f" • Cọc {q['pile_total_m']:.1f} md" if q["pile_total_m"] > 0 else "")
            + ")."
        )
