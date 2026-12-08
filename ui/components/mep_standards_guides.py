"""Hướng dẫn kỹ thuật & Thuyết minh tính toán MEP chuẩn QCVN/TCVN Việt Nam (thay số động)."""

from __future__ import annotations

from typing import Dict, List

import pandas as pd
import streamlit as st

from core.mep.mep_models import MEPProjectInput
from core.mep.mep_plumbing_models import MEPFullDesignResult

ROOM_TYPE_LABELS: Dict[str, str] = {
    "living": "Phòng khách",
    "kitchen": "Phòng Bếp & Ăn",
    "bedroom": "Phòng ngủ",
    "wc": "WC / Nhà tắm",
    "stair_hall": "Cầu thang / Hành lang",
    "balcony": "Ban công",
    "rooftop": "Sân thượng",
    "basement_garage": "Gara / Tầng hầm",
    "study": "Phòng thờ / Làm việc",
}

ROOM_TYPE_FROM_LABEL: Dict[str, str] = {v: k for k, v in ROOM_TYPE_LABELS.items()}

ROOM_LUX_STD: Dict[str, int] = {
    "living": 200,
    "kitchen": 300,
    "bedroom": 150,
    "wc": 150,
    "stair_hall": 100,
    "balcony": 100,
    "rooftop": 75,
    "basement_garage": 100,
    "study": 300,
}


def build_electrical_equipment_schedule_df(full_res: MEPFullDesignResult) -> pd.DataFrame:
    """Tổng hợp Bảng Thiết bị Điện chi tiết theo từng phòng (đèn, công tắc, ổ cắm, thiết bị lớn)."""
    mep_in = full_res.mep_input
    elec = full_res.electrical
    light_map = {lr.room_id: lr for lr in elec.lighting_results}

    all_circuits = [c for p in elec.db_panels for c in p.circuits] + list(elec.msb_panel.circuits)
    sockets_by_room: Dict[str, List[str]] = {}
    for c in all_circuits:
        for sk in c.sockets:
            sockets_by_room.setdefault(sk.room_id, []).append(sk.socket_type)

    rows = []
    for r in mep_in.rooms:
        lr = light_map.get(r.room_id)
        n_lights = lr.num_fixtures if lr else 0
        light_w = lr.total_power_w if lr else 0.0
        lum_name = lr.luminaire_name if lr else "LED Downlight 12W"

        if r.room_type == "stair_hall":
            sw_txt = "2× Công tắc đảo chiều (2 chiều)"
        elif r.room_type in ("living", "kitchen"):
            sw_txt = "1× Mặt 2–3 hạt 1 chiều"
        else:
            sw_txt = "1× Mặt 1–2 hạt 1 chiều"

        sk_list = sockets_by_room.get(r.room_id, [])
        n_sk_std = sum(1 for s in sk_list if s == "doi_thuong")
        n_sk_wet = sum(1 for s in sk_list if s == "chong_am")
        if n_sk_std == 0 and n_sk_wet == 0 and r.room_type != "stair_hall":
            if r.is_wet_zone:
                n_sk_wet = 1
            else:
                n_sk_std = 2 if r.room_type in ("living", "bedroom", "study") else 1

        heavy_items: List[str] = []
        p_heavy_w = 0.0
        if r.has_ac and r.ac_btu > 0:
            ac_w = round(r.ac_btu / 9000.0 * 950.0, 0)
            heavy_items.append(f"ĐHKK {r.ac_btu:,} BTU ({int(ac_w)}W)")
            p_heavy_w += ac_w
        if r.has_induction_cooker:
            heavy_items.append("Bếp từ đôi (3.500W • CB riêng 20A)")
            p_heavy_w += 3500.0
        if r.has_water_heater:
            heavy_items.append("Bình nóng lạnh (2.500W • RCBO 30mA)")
            p_heavy_w += 2500.0
        if r.has_washing_machine:
            heavy_items.append("Máy giặt (2.000W • RCBO 30mA)")
            p_heavy_w += 2000.0

        p_sk_w = (n_sk_std + n_sk_wet) * 300.0
        p_total_kw = round((light_w + p_sk_w + p_heavy_w) / 1000.0, 2)
        rows.append(
            {
                "Tầng": r.story_name,
                "Mã phòng": r.room_id,
                "Chức năng phòng": f"{r.label} ({ROOM_TYPE_LABELS.get(r.room_type, r.room_type)})",
                "Chiếu sáng": f"{n_lights}× {lum_name} ({int(light_w)}W)",
                "Công tắc": sw_txt,
                "Ổ cắm đôi": n_sk_std,
                "Ổ cắm IP44 (Ẩm)": n_sk_wet,
                "Thiết bị công suất lớn": "; ".join(heavy_items) if heavy_items else "—",
                "Tổng P_đm (kW)": p_total_kw,
                "Bảo vệ yêu cầu": "RCBO 30mA (QCVN 12)" if r.is_wet_zone else "MCB + PE nối đất",
            }
        )
    return pd.DataFrame(rows)


def render_mep_step1_guide(mep_in: MEPProjectInput) -> None:
    """Hướng dẫn tiêu chuẩn thiết lập mặt bằng công năng & hộp kỹ thuật MEP."""
    with st.expander("📖 Hướng dẫn Phân khu Công năng & Nguyên tắc Hộp kỹ thuật MEP (QCVN 12:2014 / TCVN 4513)", expanded=False):
        st.markdown(
            """
#### 1. Nguyên tắc phân loại phòng & Khu vực ẩm ướt (QCVN 12:2014/BXD)
- **Khu vực ẩm ướt bắt buộc RCBO 30mA:** WC/nhà tắm, phòng bếp, ban công, sân thượng, tầng hầm gara và mọi ổ cắm đặt gần vòi nước (< 1.5 m).
- **Hộp kỹ thuật cấp–thoát nước (Water Shaft):** Nên bố trí **thẳng trục từ Tầng 1 lên Mái** sát cụm WC/cầu thang (kích thước tối thiểu 400×600 mm) để tránh phải bẻ ngang ống thoát phân D114 xuyên qua dầm chính.
- **Tủ điện tầng (DB):** Đặt tại sảnh thang cao độ +1.50 m cách sàn, tránh đặt chung vách ẩm với hộp gen nước hoặc sau cánh cửa mở che khuất thao tác.

#### 2. Bảng quy chuẩn độ rọi & hệ số thiết kế áp dụng mặc định
| Loại phòng | Độ rọi tối thiểu $E_{tc}$ (TCVN 7114-1) | Ổ cắm chuẩn | Bắt buộc RCBO 30mA | Ghi chú công tắc / đấu nối |
| :--- | :---: | :--- | :---: | :--- |
| **Phòng khách** | 200 lx | Ổ đôi 2P+E cao +0.40m | Không | Chia 2–3 tuyến đèn (trần chính + viền) |
| **Phòng Bếp & Ăn** | 300 lx | Ổ IP44 +1.10m; lộ riêng Bếp từ 20A | **Có** | Cáp bếp từ tối thiểu 2×4.0 + 1×4.0E |
| **Phòng ngủ** | 150 lx | Ổ đôi +0.40m (2 bên giường) | Không | Nên dùng công tắc đảo chiều cửa – đầu giường |
| **WC / Nhà tắm** | 150 lx | Ổ chống nước IP44 +1.20m | **Có** | Đẳng thế tiếp địa PE; bình nóng lạnh công tắc 2P 20A |
| **Cầu thang / Sảnh** | 100 lx | Ổ bảo trì +0.40m | Không | **Công tắc đảo chiều (2 chiều)** hoặc trung gian (3 chiều) |
| **Gara / Sân thượng** | 75–100 lx | Ổ chống nước IP65 +1.20m | **Có** | Đèn chống ẩm IP65, van khóa nước riêng |
            """
        )
        st.caption(
            f"📌 Quy mô hiện hành: **{mep_in.width_m:.1f}×{mep_in.length_m:.1f} m**, "
            f"**{len(mep_in.rooms)} phòng** trên **{mep_in.num_stories} tầng nổi** "
            f"({'có tầng hầm' if mep_in.has_basement else 'không hầm'}), "
            f"nhu cầu dự kiến cho **{mep_in.occupants} người**."
        )


def render_mep_electrical_guide(full_res: MEPFullDesignResult) -> None:
    """Thuyết minh tính toán Hệ thống Điện theo TCVN 7114, 9206, 9207, 9385 & QCVN 12:2014."""
    elec = full_res.electrical
    gr = elec.grounding
    msb = elec.msb_panel
    vdrop_max = max(elec.max_total_vdrop_lighting_pct, elec.max_total_vdrop_power_pct)
    gem_txt = "bổ sung hóa chất giảm điện trở GEM" if gr.use_gem_backfill else "đất tự nhiên"
    gr_stat = "ĐẠT" if gr.grounding_ok else "CHƯA ĐẠT"

    st.markdown(
        "### 📖 Thuyết minh Cơ sở Tính toán & Tiêu chuẩn Hệ thống Điện\n\n"
        "#### 1. Căn cứ tiêu chuẩn áp dụng\n"
        "- **QCVN 12:2014/BXD:** Quy chuẩn kỹ thuật quốc gia về hệ thống điện của nhà ở và công trình công cộng.\n"
        "- **TCVN 7114-1:2008:** Ecgônômi — Chiếu sáng nơi làm việc và sinh hoạt trong nhà.\n"
        "- **TCVN 9206:2012 & TCVN 9207:2012:** Đặt thiết bị điện & đặt đường dây dẫn điện trong nhà ở, công trình công cộng.\n"
        "- **TCVN 9385:2012 & TCVN 7447-5-54:** Chống sét, chống sét lan truyền SPD và hệ thống nối đất an toàn.\n\n"
        "#### 2. Công thức tính toán & Thay số công trình hiện hành\n"
        "1. **Tính toán chiếu sáng (Phương pháp Hệ số sử dụng — Lumen Method):**\n"
        "   $$N = \\frac{E_{tc} \\cdot S}{\\Phi_{den} \\cdot UF \\cdot MF}$$\n"
        f"   - Tổng số bộ đèn toàn công trình: **{elec.total_fixtures} bộ**, tổng số công tắc: **{elec.total_switches} vị trí**, tổng số ổ cắm: **{elec.total_sockets} điểm**.\n\n"
        "2. **Tính toán phụ tải & Chọn CB tổng MSB (TCVN 9206:2012):**\n"
        "   $$P_{tt} = K_s \\cdot \\sum P_{dm} \\quad;\\quad I_b = \\begin{cases} \\dfrac{P_{tt}}{0.22 \\cdot \\cos\\varphi} & (\\text{1 pha 220V}) \\\\[6pt] \\dfrac{P_{tt}}{\\sqrt{3} \\cdot 0.38 \\cdot \\cos\\varphi} & (\\text{3 pha 380V}) \\end{cases}$$\n"
        f"   - Công trình hiện hành: tổng công suất đặt **{elec.total_p_installed_kw:.2f} kW**, hệ số đồng thời $K_s = {elec.global_ks:.2f}$ → công suất tính toán **{elec.total_p_calc_kw:.2f} kW**.\n"
        f"   - Chế độ nguồn: **{elec.phase_mode}** • Dòng tính toán $I_b = {elec.total_ib_a:.1f}$ A • Áptômát tổng MSB: **{msb.main_breaker_type} {msb.main_poles} {msb.main_in_a}A** • Cáp trục tổng: **{msb.feeder_cable_spec}**.\n\n"
        "3. **Phối hợp bảo vệ, Sụt áp & Cân pha (TCVN 9207:2012 / QCVN 12:2014):**\n"
        "   - Điều kiện chọn dây và CB: $I_b \\le I_n \\le I_z$ (nhiệt độ môi trường 35°C, luồn ống PVC âm tường).\n"
        f"   - Giới hạn sụt áp từ công tơ đến điểm xa nhất: $\\Delta U \\le 3.0\\%$ (chiếu sáng) và $\\le 5.0\\%$ (ổ cắm/động lực). Giá trị lớn nhất hiện tại: **{vdrop_max:.2f}%**.\n"
        f"   - Độ lệch pha 3 pha L1–L2–L3: **{elec.phase_imbalance_pct:.1f}%** (yêu cầu $\\le 15.0\\%$).\n"
        "   - Mọi lộ khu ẩm ướt (WC, bếp, bình nóng lạnh, máy giặt, sân thượng) bắt buộc bảo vệ bằng **RCBO dòng rò 30 mA**.\n\n"
        "4. **Hệ thống Tiếp địa an toàn & Chống sét lan truyền SPD (TCVN 9385:2012):**\n"
        "   $$R_1 = \\frac{\\rho}{2\\pi L} \\ln\\left(\\frac{4L}{d}\\right) \\quad;\\quad R_{nd} = \\frac{R_1}{n \\cdot \\eta} \\parallel R_{bang}$$\n"
        f"   - Điện trở suất đất $\\rho = {gr.soil_resistivity_ohm_m:.0f}$ Ω·m • Cấu hình: **{gr.num_rods} cọc đồng D{int(gr.rod_diam_mm)} dài {gr.rod_length_m:.1f} m** (bước {gr.rod_spacing_m:.1f} m, {gem_txt}) nối băng đồng **{gr.copper_strip_spec}**.\n"
        f"   - Kết quả: **$R_{{nd}} = {gr.r_ground_ohm:.2f}$ Ω $\\le {gr.r_limit_ohm:.1f}$ Ω** ({gr_stat}) • Dây PE trục chính: **Cu/PVC {gr.earth_cable_mm2:g} mm²** • Chống sét lan truyền: **{msb.spd_spec}**."
    )


def render_mep_water_guide(full_res: MEPFullDesignResult) -> None:
    """Thuyết minh tính toán Hệ thống Cấp nước theo TCVN 4513:1988."""
    ws = full_res.water_supply
    mep_in = full_res.mep_input
    solar_txt = f"{ws.solar_heater.volume_l} L" if ws.solar_heater.volume_l else "Không sử dụng"
    press_stat = "ĐẠT" if ws.pressure_ok else "CẦN BỔ SUNG BƠM TĂNG ÁP"

    st.markdown(
        "### 📖 Thuyết minh Cơ sở Tính toán Hệ thống Cấp nước (TCVN 4513:1988)\n\n"
        "#### 1. Tiêu chuẩn dùng nước & Định cỡ Bể chứa / Bồn mái / NLMT\n"
        f"- Tiêu chuẩn dùng nước sinh hoạt nhà phố đô thị: 200 L/người·ngày với **{mep_in.occupants} người** → nhu cầu ngày **{ws.daily_demand_m3:.2f} m³/ngày**.\n"
        f"- **Bể nước ngầm (BTCT chống thấm):** Dự trữ 1.0–1.5 ngày dùng nước → chọn **{ws.underground_tank.volume_m3:.1f} m³**.\n"
        f"- **Bồn nước mái Inox (SUS 304):** Dự trữ 0.5–1.0 ngày → chọn **{ws.roof_tank.volume_l:,} L**, đặt trên chân đế thép hình cao tối thiểu +0.8–1.0 m so với sàn mái để cấp tự chảy cho máy NLMT.\n"
        f"- **Máy nước nóng Năng lượng mặt trời (NLMT):** Quy đổi 50–60 L/người → **{solar_txt}**.\n\n"
        "#### 2. Lưu lượng tính toán & Thủy lực ống PPR (Hazen-Williams)\n"
        "$$q = 0.2 \\cdot \\alpha \\cdot \\sqrt{N} \\quad (\\text{L/s}) \\qquad;\\qquad h_f = 10.67 \\cdot \\frac{L \\cdot Q^{1.852}}{C^{1.852} \\cdot D^{4.87}}$$\n"
        f"- Lưu lượng đỉnh toàn nhà: **$Q_{{max}} = {ws.peak_flow_l_s:.2f}$ L/s** • Hệ số nhám ống nhựa hàn nhiệt PPR: $C = 140$.\n"
        "- **Quy chuẩn áp lực ống PPR:** Đường nước lạnh dùng **PPR PN16**, đường nước nóng NLMT và tuyến bơm đẩy dùng **PPR PN20** chịu nhiệt 95°C.\n"
        "- **Vận tốc giới hạn tránh ồn & búa nước:** $v \\le 1.5$ m/s (ống nhánh phòng) và $v \\le 2.0$ m/s (ống trục đứng).\n\n"
        "#### 3. Kiểm tra cột áp tự do tầng áp mái & Hệ thống Bơm + 2 Phao điện\n"
        "- Yêu cầu cột áp tự do tại vòi sen tầng trên cùng: $H_{td} \\ge 7.0$ m cột nước (khi chỉ tự chảy từ bồn mái cao 2.5–3.5 m sẽ yếu, cần **bơm tăng áp điện tử**).\n"
        f"- Cột áp tầng áp mái sau thiết kế: **$H_{{td}} = {ws.top_floor_free_head_m:.1f}$ m** ({press_stat}).\n"
        f"- **Bơm đẩy bể ngầm → bồn mái:** {ws.transfer_pump.model_spec} — bắt buộc đấu nối tiếp qua **2 phao điện an toàn 12V/24V** (phao trên ngắt chống tràn, phao dưới ngắt chống chạy khô cháy phớt bơm).\n"
        "- **Chống nước nóng trào ngược:** Bắt buộc lắp **van 1 chiều lá lật đồng** trên nhánh cấp lạnh vào bình bảo ôn NLMT và **ống thông hơi chịu nhiệt PPR PN20** cao hơn đỉnh bồn lạnh tối thiểu 300 mm."
    )


def render_mep_drainage_guide(full_res: MEPFullDesignResult) -> None:
    """Thuyết minh tính toán Hệ thống Thoát nước & Bể tự hoại 3 ngăn theo TCVN 4474:1987."""
    dr = full_res.drainage
    sp = dr.septic_tank
    st.markdown(
        "### 📖 Thuyết minh Cơ sở Tính toán Hệ thống Thoát nước & Bể tự hoại (TCVN 4474:1987)\n\n"
        "#### 1. Nguyên tắc tách riêng 3 hệ ống thoát chuẩn Việt Nam\n"
        "1. **Hệ Nước Đen (Xí — uPVC D114 Class 2/3):** Tách riêng hoàn toàn khỏi nước xám, dẫn thẳng về **Ngăn 1 (Ngăn chứa)** của Bể tự hoại 3 ngăn để tránh xà phòng/hóa chất tẩy rửa làm chết vi sinh yếm khí.\n"
        f"2. **Hệ Nước Xám (Lavabo, Sen tắm, Sàn WC, Chậu rửa bếp — uPVC D60/D90):** Nước thải bếp bắt buộc qua **Bẫy tách mỡ ({dr.grease_trap_l} L)** trước khi xả ra hố ga tổng ngoài nhà (ngăn tắc mỡ đường ống ngang).\n"
        f"3. **Hệ Nước Mưa mái & Ban công (uPVC D90/D114):** Tính theo cường độ mưa thiết kế, tách riêng **{dr.num_storm_risers} trục đứng D{dr.storm_riser_dn_mm}** xả trực tiếp ra mương/hố ga thoát nước mưa.\n"
        f"4. **Hệ Thông hơi chống hút xi-phông (uPVC D{dr.vent_riser_dn_mm}):** Nối song song trục thoát phân từ tầng 1 xuyên qua sàn mái tối thiểu +0.70 m (lắp chụp chữ U / nấm thông hơi), chống hôi ngược và mất nút nước bồn cầu.\n\n"
        "#### 2. Công thức thủy lực dòng chảy không đầy (Manning)\n"
        "$$v = \\frac{1}{n} \\cdot R_h^{2/3} \\cdot i^{1/2} \\qquad (n_{uPVC} = 0.010)$$\n"
        "- Yêu cầu tự làm sạch cặn lắng: $v \\ge 0.70$ m/s • Độ đầy cho phép ống ngang: $h/D \\le 0.60$ • Độ dốc lắp đặt tiêu chuẩn: 2.0%–3.0% (ống D60/D90) và 1.0%–2.0% (ống D114).\n"
        f"- Tổng lưu lượng thiết kế: Nước đen **{dr.total_black_flow_l_s:.2f} L/s**, Nước xám **{dr.total_grey_flow_l_s:.2f} L/s**, Nước mưa **{dr.storm_flow_l_s:.2f} L/s**.\n\n"
        "#### 3. Cấu tạo Bể tự hoại 3 ngăn chuẩn thi công (50% – 25% – 25%)\n"
        f"- Thể tích hữu ích: **{sp.volume_useful_m3:.2f} m³** • Kích thước lòng trong: **$L \\times B = {sp.length_m:.2f} \\times {sp.width_m:.2f}$ m** • Chia 3 ngăn (Chứa – Lắng – Lọc): **{sp.chamber_lengths_m} m**.\n"
        "- Ống vào và ống ra bắt buộc dùng **Tê (T) giảm chấn cắm sâu dưới mực nước 0.30–0.40 m** để không phá vỡ lớp váng sinh học bề mặt; ống ra đặt thấp hơn ống vào tối thiểu 50–100 mm.\n"
        f"- Kiểm tra giao cắt kết cấu móng: **{sp.foundation_clash_warning}**."
    )
