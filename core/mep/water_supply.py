"""Tính toán Hệ thống Cấp nước Lạnh, Nước nóng NLMT, Bể chứa & Bơm theo TCVN 4513:1988."""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from core.mep.mep_models import MEPProjectInput
from core.mep.mep_plumbing_models import PumpSpec, TankSpec, WaterPipeSegment, WaterSupplyResult

# Đương lượng cấp nước N của từng thiết bị vệ sinh theo Bảng 1 TCVN 4513:1988
FIXTURE_UNITS_COLD: Dict[str, float] = {
    "wc": 0.50,
    "lavabo": 0.33,
    "shower": 1.00,
    "kitchen_sink": 1.00,
    "washing_machine": 1.00,
    "bibcock": 1.00,
}

FIXTURE_UNITS_HOT: Dict[str, float] = {
    "lavabo": 0.33,
    "shower": 0.67,
    "kitchen_sink": 0.67,
}

# Bảng ống PPR tiêu chuẩn: (DN ngoài mm, đường kính trong mm)
_PPR_COLD_PN16: List[Tuple[int, float]] = [
    (20, 14.4),
    (25, 18.0),
    (32, 23.2),
    (40, 29.0),
    (50, 36.2),
    (63, 45.8),
]

_PPR_HOT_PN20: List[Tuple[int, float]] = [
    (20, 13.2),
    (25, 16.6),
    (32, 21.2),
    (40, 26.6),
    (50, 33.2),
]

_ROOF_TANK_SIZES_L = [1000, 1500, 2000, 2500, 3000, 4000, 5000]
_SOLAR_SIZES_L = [160, 200, 240, 300, 360, 450, 500]
_PUMP_POWERS_KW = [0.37, 0.55, 0.75, 1.10, 1.50, 2.20]


def _calc_peak_flow_tcvn4513(total_n: float, alpha: float = 1.2) -> float:
    """Lưu lượng tính toán giây q (L/s) cho nhà ở theo TCVN 4513:1988."""
    if total_n <= 0.0:
        return 0.0
    q_calc = 0.2 * alpha * math.sqrt(total_n) + 0.002 * total_n
    return round(max(0.20, q_calc), 3)


def _select_ppr_pipe(
    flow_l_s: float,
    is_hot: bool,
    length_m: float,
    min_dn_mm: int = 20,
    v_max_m_s: float = 1.50,
) -> Tuple[int, float, float, float]:
    """Chọn (DN_mm, inner_d_mm, velocity_m_s, head_loss_m) theo Hazen-Williams (C=140) & v <= 1.5 m/s."""
    table = _PPR_HOT_PN20 if is_hot else _PPR_COLD_PN16
    q_m3_s = max(flow_l_s, 0.05) / 1000.0
    chosen = table[-1]
    chosen_v = 0.0
    for dn, d_in_mm in table:
        if dn < min_dn_mm:
            continue
        d_m = d_in_mm / 1000.0
        area = math.pi * (d_m ** 2) / 4.0
        v = q_m3_s / max(area, 1e-9)
        chosen = (dn, d_in_mm)
        chosen_v = v
        if v <= v_max_m_s:
            break

    dn_sel, d_in_sel = chosen
    d_m = d_in_sel / 1000.0
    # Hazen-Williams C = 140 cho ống nhựa PPR trơn, nhân 1.20 kể tổn thất cục bộ van/co/tê
    c_hw = 140.0
    hf_linear = 10.67 * max(length_m, 0.5) * (q_m3_s ** 1.852) / ((c_hw ** 1.852) * (d_m ** 4.87))
    h_loss = round(1.20 * hf_linear, 3)
    return dn_sel, d_in_sel, round(chosen_v, 2), h_loss


def design_water_supply_system(mep_input: MEPProjectInput) -> WaterSupplyResult:
    """Thiết kế đồng bộ cấp nước lạnh/nóng, bể ngầm, bồn mái, NLMT, bơm đẩy & bơm tăng áp."""
    occ = max(2, int(mep_input.occupants))
    q_person_l = 200.0  # TCVN 4513:1988 nhà ở đô thị đầy đủ tiện nghi
    q_daily_m3 = round((occ * q_person_l) / 1000.0, 2)

    # Thống kê đương lượng theo từng tầng
    story_cold_n: Dict[int, float] = {}
    story_hot_n: Dict[int, float] = {}
    for room in mep_input.rooms:
        c_n = 0.0
        h_n = 0.0
        for fx_key, qty in (room.fixtures or {}).items():
            cnt = max(0, int(qty))
            c_n += cnt * FIXTURE_UNITS_COLD.get(fx_key, 0.0)
            h_n += cnt * FIXTURE_UNITS_HOT.get(fx_key, 0.0)
        if c_n > 0.0:
            story_cold_n[room.story_index] = round(story_cold_n.get(room.story_index, 0.0) + c_n, 2)
        if h_n > 0.0:
            story_hot_n[room.story_index] = round(story_hot_n.get(room.story_index, 0.0) + h_n, 2)

    total_n_cold = round(sum(story_cold_n.values()), 2)
    if total_n_cold <= 0.0:
        total_n_cold = 3.0
    total_n_hot = round(sum(story_hot_n.values()), 2)
    peak_q_l_s = _calc_peak_flow_tcvn4513(total_n_cold)

    # 1. Định cỡ Bể nước ngầm (dự trữ 1.5 ngày, tối thiểu 2.0 m³)
    ug_vol_m3 = max(2.0, math.ceil((1.5 * q_daily_m3) * 2.0) / 2.0)
    ug_h = 1.40
    ug_w = round(min(1.80, max(1.10, mep_input.width_m * 0.28)), 2)
    ug_l = round(max(1.40, ug_vol_m3 / (ug_w * ug_h)), 2)
    ug_tank = TankSpec(
        tank_type="underground",
        volume_l=int(round(ug_vol_m3 * 1000)),
        volume_m3=round(ug_vol_m3, 2),
        length_m=ug_l,
        width_m=ug_w,
        height_m=round(ug_h + 0.30, 2),
        material_spec="Bể ngầm BTCT chống thấm / Bồn ngầm Inox chôn sẵn",
        note=f"Dự trữ 1.5 ngày dùng nước ({q_daily_m3:.2f} m³/ngày × 1.5), mực nước hữu ích {ug_h:.1f}m.",
    )

    # 2. Định cỡ Bồn nước mái Inox (dự trữ 1.0 ngày)
    roof_req_l = max(1000.0, q_daily_m3 * 1000.0)
    roof_l = next((sz for sz in _ROOF_TANK_SIZES_L if sz >= roof_req_l), _ROOF_TANK_SIZES_L[-1])
    roof_tank = TankSpec(
        tank_type="roof",
        volume_l=roof_l,
        volume_m3=round(roof_l / 1000.0, 2),
        length_m=1.90 if roof_l <= 2000 else 2.40,
        width_m=1.20 if roof_l <= 2000 else 1.45,
        height_m=1.35 if roof_l <= 2000 else 1.60,
        material_spec=f"Bồn Inox SUS 304 ngang {roof_l:,} lít + phao điện chống tràn/chống cạn",
        note="Đặt trên khung chân sắt V50 mạ kẽm, cao hơn sàn mái ≥ 1.0m.",
    )

    # 3. Định cỡ Máy nước nóng NLMT (45 lít/người)
    if mep_input.has_solar_water_heater:
        solar_req = max(160.0, occ * 45.0)
        solar_l = next((sz for sz in _SOLAR_SIZES_L if sz >= solar_req), _SOLAR_SIZES_L[-1])
        solar_spec = TankSpec(
            tank_type="solar_heater",
            volume_l=solar_l,
            volume_m3=round(solar_l / 1000.0, 2),
            length_m=2.0,
            width_m=round(1.6 + 0.002 * solar_l, 2),
            height_m=1.2,
            material_spec=f"Máy nước nóng NLMT ống chân không {solar_l} lít (có bình phụ / cấp từ bồn mái)",
            note="Kết hợp van 1 chiều & ống thông hơi PPR chịu nhiệt dẫn cao hơn đỉnh bồn mái.",
        )
    else:
        solar_spec = TankSpec("solar_heater", 0, 0.0, 0.0, 0.0, 0.0, "Không lắp NLMT (dùng bình nóng lạnh cục bộ)", "")

    # 4. Mạng ống cấp nước PPR (Ống bơm đẩy + Trục đứng lạnh + Trục đứng nóng + Nhánh tầng)
    pipes: List[WaterPipeSegment] = []
    riser_h = round(mep_input.total_height_m + (mep_input.basement_depth_m if mep_input.has_basement else 1.2) + 1.5, 1)

    # 4a. Ống đẩy từ bể ngầm lên bồn mái (bơm đầy bồn mái trong 0.5h)
    q_pump_m3_h = round(max(1.8, (roof_l / 1000.0) / 0.5), 2)
    q_pump_l_s = round(q_pump_m3_h / 3.6, 3)
    dn_p, din_p, v_p, hl_p = _select_ppr_pipe(q_pump_l_s, is_hot=False, length_m=riser_h + 4.0, min_dn_mm=25)
    pipes.append(
        WaterPipeSegment(
            segment_id="WP-PUMP-UP",
            system="pump_rising",
            story_index=0,
            label="Ống đẩy từ Bể ngầm lên Bồn mái",
            fixture_units_n=0.0,
            flow_l_s=q_pump_l_s,
            dn_mm=dn_p,
            inner_d_mm=din_p,
            ppr_pn="PN16",
            velocity_m_s=v_p,
            length_m=round(riser_h + 4.0, 1),
            head_loss_m=hl_p,
            velocity_ok=bool(v_p <= 2.0),
        )
    )

    # 4b. Trục đứng cấp nước lạnh chính từ bồn mái xuống hộp kỹ thuật
    min_cold_riser_dn = 32 if mep_input.num_stories >= 3 else 25
    dn_cr, din_cr, v_cr, hl_cr = _select_ppr_pipe(peak_q_l_s, is_hot=False, length_m=mep_input.total_height_m + 2.0, min_dn_mm=min_cold_riser_dn)
    pipes.append(
        WaterPipeSegment(
            segment_id="WP-COLD-RISER",
            system="cold",
            story_index=0,
            label="Trục đứng cấp nước lạnh chính (Hộp gen)",
            fixture_units_n=total_n_cold,
            flow_l_s=peak_q_l_s,
            dn_mm=dn_cr,
            inner_d_mm=din_cr,
            ppr_pn="PN16",
            velocity_m_s=v_cr,
            length_m=round(mep_input.total_height_m + 2.0, 1),
            head_loss_m=hl_cr,
            velocity_ok=bool(v_cr <= 2.0),
        )
    )

    # 4c. Trục đứng nước nóng NLMT (nếu có)
    if mep_input.has_solar_water_heater and total_n_hot > 0.0:
        q_hot_l_s = _calc_peak_flow_tcvn4513(total_n_hot)
        min_hot_dn = 32 if mep_input.num_stories >= 5 else 25
        dn_hr, din_hr, v_hr, hl_hr = _select_ppr_pipe(q_hot_l_s, is_hot=True, length_m=mep_input.total_height_m + 2.5, min_dn_mm=min_hot_dn)
        pipes.append(
            WaterPipeSegment(
                segment_id="WP-HOT-RISER",
                system="hot",
                story_index=0,
                label="Trục đứng cấp nước nóng NLMT (PPR PN20)",
                fixture_units_n=total_n_hot,
                flow_l_s=q_hot_l_s,
                dn_mm=dn_hr,
                inner_d_mm=din_hr,
                ppr_pn="PN20",
                velocity_m_s=v_hr,
                length_m=round(mep_input.total_height_m + 2.5, 1),
                head_loss_m=hl_hr,
                velocity_ok=bool(v_hr <= 2.0),
            )
        )

    # 4d. Các tuyến nhánh cấp nước lạnh & nóng theo từng tầng
    for s_idx in sorted(story_cold_n.keys()):
        n_c = story_cold_n[s_idx]
        q_c = _calc_peak_flow_tcvn4513(n_c)
        tag = "HM" if s_idx == -1 else f"T{s_idx + 1}"
        b_len = round(max(6.0, mep_input.width_m + 3.5), 1)
        dn_b, din_b, v_b, hl_b = _select_ppr_pipe(q_c, is_hot=False, length_m=b_len, min_dn_mm=20)
        pipes.append(
            WaterPipeSegment(
                segment_id=f"WP-COLD-{tag}",
                system="cold",
                story_index=s_idx,
                label=f"Ống nhánh nước lạnh {tag} (có van khóa tổng WC)",
                fixture_units_n=n_c,
                flow_l_s=q_c,
                dn_mm=dn_b,
                inner_d_mm=din_b,
                ppr_pn="PN16",
                velocity_m_s=v_b,
                length_m=b_len,
                head_loss_m=hl_b,
                velocity_ok=bool(v_b <= 2.0),
            )
        )
        if mep_input.has_solar_water_heater and story_hot_n.get(s_idx, 0.0) > 0.0:
            n_h = story_hot_n[s_idx]
            q_h = _calc_peak_flow_tcvn4513(n_h)
            dn_bh, din_bh, v_bh, hl_bh = _select_ppr_pipe(q_h, is_hot=True, length_m=round(b_len * 0.85, 1), min_dn_mm=20)
            pipes.append(
                WaterPipeSegment(
                    segment_id=f"WP-HOT-{tag}",
                    system="hot",
                    story_index=s_idx,
                    label=f"Ống nhánh nước nóng {tag} (PPR PN20)",
                    fixture_units_n=n_h,
                    flow_l_s=q_h,
                    dn_mm=dn_bh,
                    inner_d_mm=din_bh,
                    ppr_pn="PN20",
                    velocity_m_s=v_bh,
                    length_m=round(b_len * 0.85, 1),
                    head_loss_m=hl_bh,
                    velocity_ok=bool(v_bh <= 2.0),
                )
            )

    # 5. Tính chọn Bơm đẩy lên mái (Q, H, P)
    h_geom_pump = mep_input.total_height_m + 1.5 + (mep_input.basement_depth_m if mep_input.has_basement else 1.4)
    h_pump_req = round(h_geom_pump + hl_p + 2.5, 1)
    p_hyd_kw = (1000.0 * 9.81 * (q_pump_m3_h / 3600.0) * h_pump_req) / (1000.0 * 0.45) * 1.25
    p_pump_kw = next((p for p in _PUMP_POWERS_KW if p >= p_hyd_kw), _PUMP_POWERS_KW[-1])
    transfer_pump = PumpSpec(
        pump_type="transfer_pump",
        required=True,
        flow_m3_h=q_pump_m3_h,
        head_m=h_pump_req,
        power_kw=p_pump_kw,
        model_spec=f"Bơm đẩy ly tâm {p_pump_kw:.2f} kW (Q≥{q_pump_m3_h:.1f} m³/h, H≥{h_pump_req:.1f} m)",
        note="Lắp kèm rơ-le phao điện tự ngắt khi bể ngầm cạn hoặc bồn mái đầy.",
    )

    # 6. Kiểm tra áp lực tự do tầng sử dụng cao nhất & Bơm tăng áp
    top_used_stories = [s for s in story_cold_n.keys() if s >= 0]
    top_s_idx = max(top_used_stories) if top_used_stories else max(0, mep_input.num_stories - 1)
    # Cao độ đáy bồn mái = tổng chiều cao nhà + 1.0m chân đế; vòi sen tầng trên cùng ở cao độ sàn tầng + 2.0m
    z_top_floor = sum(mep_input.story_heights_m[:top_s_idx])
    z_roof_tank_bot = mep_input.total_height_m + 1.0
    top_branch_loss = next((p.head_loss_m for p in pipes if p.segment_id == f"WP-COLD-T{top_s_idx + 1}"), 0.5)
    static_free_head = round(max(0.5, z_roof_tank_bot - (z_top_floor + 2.0) - top_branch_loss - 0.35 * hl_cr), 2)
    min_free_head = 7.0  # Áp lực tự do tối thiểu cho sen tắm/bình nóng lạnh hoạt động mạnh

    booster_needed = static_free_head < min_free_head
    booster_active = bool(booster_needed and mep_input.has_booster_pump)
    booster_add_head = 15.0 if booster_active else 0.0
    effective_free_head = round(static_free_head + booster_add_head, 2)
    pressure_ok = bool(effective_free_head >= min_free_head - 1e-6)

    booster_pump = PumpSpec(
        pump_type="booster_pump",
        required=booster_needed,
        flow_m3_h=round(max(2.0, peak_q_l_s * 3.6), 2),
        head_m=15.0 if booster_needed else 0.0,
        power_kw=0.37 if booster_needed else 0.0,
        model_spec=(
            "Bơm tăng áp biến tần 0.37 kW (chịu nhiệt lắp sau đầu ra bồn mái)"
            if booster_active
            else ("Cần bổ sung bơm tăng áp 0.37 kW cho tầng trên cùng" if booster_needed else "Không cần bơm tăng áp (đủ cột áp tự chảy)")
        ),
        note=(
            f"Cột áp tự chảy tầng trên cùng chỉ đạt {static_free_head:.2f}m < {min_free_head:.1f}m — bắt buộc dùng bơm tăng áp."
            if booster_needed
            else f"Cột áp tự chảy đạt {static_free_head:.2f}m ≥ {min_free_head:.1f}m."
        ),
    )

    vel_all_ok = all(p.velocity_ok for p in pipes)
    qa_checks: List[Dict[str, Any]] = [
        {
            "code": "QC-MW-01",
            "title": "Dung tích bể ngầm & bồn mái đáp ứng dự trữ (TCVN 4513:1988)",
            "status": "PASS" if (ug_tank.volume_m3 >= q_daily_m3 and roof_tank.volume_m3 >= 0.7 * q_daily_m3) else "FAIL",
            "detail": f"Q_ngđ={q_daily_m3:.2f} m³/ng ({occ} người) • Bể ngầm {ug_tank.volume_m3:.1f} m³ • Bồn mái {roof_tank.volume_l:,} L",
        },
        {
            "code": "QC-MW-02",
            "title": "Vận tốc dòng chảy mạng ống PPR (v ≤ 2.0 m/s — TCVN 4513:1988)",
            "status": "PASS" if vel_all_ok else "FAIL",
            "detail": f"Max v = {max((p.velocity_m_s for p in pipes), default=0.0):.2f} m/s trên {len(pipes)} tuyến ống PPR",
        },
        {
            "code": "QC-MW-03",
            "title": "Áp lực tự do tầng sử dụng cao nhất (H_td ≥ 7.0 m)",
            "status": "PASS" if pressure_ok else "FAIL",
            "detail": f"Tự chảy {static_free_head:.2f} m → Hiệu dụng {effective_free_head:.2f} m ({'Có bơm tăng áp' if booster_active else 'Không có bơm tăng áp'})",
        },
    ]

    return WaterSupplyResult(
        occupants=occ,
        daily_demand_l_per_person=q_person_l,
        daily_demand_m3=q_daily_m3,
        total_fixture_units_n=total_n_cold,
        peak_flow_l_s=peak_q_l_s,
        underground_tank=ug_tank,
        roof_tank=roof_tank,
        solar_heater=solar_spec,
        transfer_pump=transfer_pump,
        booster_pump=booster_pump,
        top_floor_static_head_m=static_free_head,
        top_floor_free_head_m=effective_free_head,
        min_free_head_m=min_free_head,
        pressure_ok=pressure_ok,
        pipes=pipes,
        qa_checks=qa_checks,
        overall_ok=all(c["status"] == "PASS" for c in qa_checks),
    )
