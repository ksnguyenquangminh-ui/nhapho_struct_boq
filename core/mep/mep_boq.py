"""Bóc tách Khối lượng (MEP BOQ) & Dự toán chi tiết Điện + Tiếp địa + Cấp thoát nước (VNĐ)."""

from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Optional

from core.mep.mep_models import MEPElectricalSummary, MEPProjectInput
from core.mep.mep_plumbing_models import (
    DrainageResult,
    MEPBOQItem,
    MEPBOQResult,
    WaterSupplyResult,
)

# Bộ đơn giá vật tư + nhân công lắp đặt tham chiếu thị trường dân dụng Việt Nam (VNĐ)
MEP_DEFAULT_UNIT_PRICES: Dict[str, int] = {
    "cable_1.5": 11_000,
    "cable_2.5": 16_500,
    "cable_4.0": 26_000,
    "cable_6.0": 39_000,
    "cable_10.0": 68_000,
    "cable_16.0": 108_000,
    "cable_25.0": 168_000,
    "cable_35.0": 235_000,
    "conduit_20": 22_000,
    "conduit_25": 29_000,
    "conduit_32": 42_000,
    "conduit_40": 58_000,
    "panel_msb": 2_800_000,
    "panel_db": 950_000,
    "mcb_unit": 185_000,
    "rcbo_30ma": 520_000,
    "mccb_main": 1_850_000,
    "spd_unit": 1_950_000,
    "led_fixture": 240_000,
    "switch_unit": 135_000,
    "socket_unit": 165_000,
    "ground_rod_d16": 420_000,
    "copper_strip_m": 210_000,
    "gem_bag": 650_000,
    "ppr_cold_20": 58_000,
    "ppr_cold_25": 78_000,
    "ppr_cold_32": 115_000,
    "ppr_cold_40": 165_000,
    "ppr_hot_20": 72_000,
    "ppr_hot_25": 98_000,
    "ppr_hot_32": 145_000,
    "water_valve": 220_000,
    "ug_tank_m3": 3_400_000,
    "roof_tank_1000l": 3_600_000,
    "solar_heater_100l": 4_200_000,
    "transfer_pump": 3_200_000,
    "booster_pump": 4_100_000,
    "upvc_60": 68_000,
    "upvc_90": 105_000,
    "upvc_114": 145_000,
    "upvc_140": 195_000,
    "floor_drain": 180_000,
    "grease_trap": 1_450_000,
    "septic_tank_m3": 4_200_000,
}


def _cable_price_key(mm2: float) -> str:
    for std in (1.5, 2.5, 4.0, 6.0, 10.0, 16.0, 25.0, 35.0):
        if mm2 <= std + 1e-6:
            return f"cable_{std}"
    return "cable_35.0"


def _conduit_price_key(dn_mm: int) -> str:
    if dn_mm <= 20:
        return "conduit_20"
    if dn_mm <= 25:
        return "conduit_25"
    if dn_mm <= 32:
        return "conduit_32"
    return "conduit_40"


def build_mep_boq(
    mep_input: MEPProjectInput,
    electrical: MEPElectricalSummary,
    water_supply: WaterSupplyResult,
    drainage: DrainageResult,
    unit_price_overrides: Optional[Dict[str, float]] = None,
) -> MEPBOQResult:
    """Tổng hợp BOQ & Dự toán MEP trực tiếp từ kết quả tính toán Điện và Cấp thoát nước."""
    prices = dict(MEP_DEFAULT_UNIT_PRICES)
    if unit_price_overrides:
        for k, v in unit_price_overrides.items():
            try:
                prices[str(k)] = int(round(float(v)))
            except (TypeError, ValueError):
                continue

    items: List[MEPBOQItem] = []

    def add_item(group: str, key: str, item: str, spec: str, unit: str, qty: float, note: str = "") -> None:
        q_clean = round(max(0.0, float(qty)), 2)
        if q_clean <= 0.0:
            return
        up = int(prices.get(key, 100_000))
        items.append(
            MEPBOQItem(
                stt=len(items) + 1,
                group=group,
                key=key,
                item=item,
                spec=spec,
                unit=unit,
                quantity=q_clean,
                unit_price_vnd=up,
                total_vnd=int(round(q_clean * up)),
                note=note,
            )
        )

    # --- 1. HỆ THỐNG ĐIỆN ---
    wire_m_by_mm2: Dict[float, float] = defaultdict(float)
    conduit_m_by_dn: Dict[int, float] = defaultdict(float)
    mcb_cnt = 0
    rcbo_cnt = 0
    mccb_cnt = 0

    all_panels = [electrical.msb_panel] + list(electrical.db_panels)
    for pnl in all_panels:
        n_live = 4 if pnl.phase_mode == "3P" else 2
        wire_m_by_mm2[pnl.feeder_phase_mm2] += pnl.feeder_length_m * n_live * 1.15
        wire_m_by_mm2[pnl.feeder_pe_mm2] += pnl.feeder_length_m * 1.15
        conduit_m_by_dn[pnl.feeder_conduit_mm] += pnl.feeder_length_m * 1.10
        if pnl.main_breaker_type == "MCCB":
            mccb_cnt += 1
        else:
            mcb_cnt += 1
        for c in pnl.circuits:
            n_c_live = 4 if c.phase == "3P" else 2
            wire_m_by_mm2[c.cable_phase_mm2] += c.length_m * n_c_live * 1.15
            wire_m_by_mm2[c.cable_pe_mm2] += c.length_m * 1.15
            conduit_m_by_dn[c.conduit_mm] += c.length_m * 1.10
            if c.breaker_type == "RCBO":
                rcbo_cnt += 1
            elif c.breaker_type == "MCCB":
                mccb_cnt += 1
            else:
                mcb_cnt += 1

    for mm2 in sorted(wire_m_by_mm2.keys()):
        add_item(
            "Điện",
            _cable_price_key(mm2),
            f"Dây cáp đồng Cu/PVC {mm2:g} mm²",
            f"Ruột đồng đơn lõi {mm2:g} mm² (gồm pha, trung tính & PE)",
            "m",
            wire_m_by_mm2[mm2],
            "Đã tính hệ số dự phòng uốn/đấu nối 1.15",
        )
    for dn in sorted(conduit_m_by_dn.keys()):
        add_item(
            "Điện",
            _conduit_price_key(dn),
            f"Ống luồn dây điện PVC cứng D{dn}",
            f"PVC chống cháy D{dn} + phụ kiện co nối",
            "m",
            conduit_m_by_dn[dn],
            "Hệ số lấp đầy ≤ 40%",
        )

    add_item("Điện", "panel_msb", "Tủ điện tổng MSB (vỏ sắt sơn tĩnh điện + thanh cái)", electrical.msb_panel.phase_mode, "tủ", 1)
    add_item("Điện", "panel_db", "Tủ điện phân phối tầng DB âm tường", f"{len(electrical.db_panels)} tầng", "tủ", len(electrical.db_panels))
    add_item("Điện", "mccb_main", "Áp-tô-mát khối MCCB tổng", f"{electrical.msb_panel.main_poles} {electrical.msb_panel.main_in_a}A", "cái", mccb_cnt)
    add_item("Điện", "rcbo_30ma", "Áp-tô-mát chống giật RCBO 30mA (khu ẩm ướt/bếp/bơm)", "1P+N 16-25A 30mA", "cái", rcbo_cnt)
    add_item("Điện", "mcb_unit", "Áp-tô-mát tép MCB nhánh & tổng tầng", "1P/2P/4P 10-63A", "cái", mcb_cnt)
    add_item("Điện", "spd_unit", "Thiết bị chống sét lan truyền SPD tại MSB", electrical.msb_panel.spd_spec, "bộ", 1)
    add_item("Điện", "led_fixture", "Bộ đèn LED chiếu sáng các phòng (Downlight/Panel/IP44-65)", "Đạt TCVN 7114-1:2008", "bộ", electrical.total_fixtures)
    add_item("Điện", "switch_unit", "Bộ công tắc 1 chiều / đảo chiều cầu thang + đế âm", "Mặt che + hạt công tắc", "bộ", electrical.total_switches)
    add_item("Điện", "socket_unit", "Bộ ổ cắm đơn/đôi/chống ẩm/điều hòa 20A + đế âm", "Có tiếp địa 3 chấu", "bộ", electrical.total_sockets)

    # --- 2. TIẾP ĐỊA & CHỐNG SÉT ---
    gr = electrical.grounding
    rod_units = gr.num_rods * (2 if gr.rod_length_m > 3.5 else 1)
    add_item("Tiếp địa & Chống sét", "ground_rod_d16", "Cọc tiếp địa đồng/thép mạ đồng D16 dài 2.4m", f"{gr.num_rods} điểm cọc (L={gr.rod_length_m}m)", "cọc", rod_units)
    strip_len = max(6.0, (gr.num_rods - 1) * gr.rod_spacing_m + 6.0)
    add_item("Tiếp địa & Chống sét", "copper_strip_m", "Băng đồng tiếp địa 25×3mm + hàn hóa nhiệt + hộp đo", gr.copper_strip_spec, "m", strip_len)
    if gr.use_gem_backfill:
        add_item("Tiếp địa & Chống sét", "gem_bag", "Hóa chất giảm điện trở đất GEM (bao 11.3kg)", f"Đất ρ={gr.soil_resistivity_ohm_m:.0f} Ω·m", "bao", max(4, gr.num_rods))

    # --- 3. CẤP NƯỚC ---
    ppr_len: Dict[tuple[str, int], float] = defaultdict(float)
    for wp in water_supply.pipes:
        sys_k = "hot" if wp.system == "hot" else "cold"
        ppr_len[(sys_k, wp.dn_mm)] += wp.length_m * 1.15

    for (sys_k, dn), l_m in sorted(ppr_len.items()):
        p_key = f"ppr_{sys_k}_{min(dn, 40 if sys_k == 'cold' else 32)}"
        pn_lbl = "PN20 (Nước nóng)" if sys_k == "hot" else "PN16 (Nước lạnh)"
        add_item("Cấp nước", p_key, f"Ống cấp nước PPR D{dn} {pn_lbl} + phụ kiện hàn nhiệt", f"DN{dn} {pn_lbl}", "m", l_m)

    n_valves = max(4, sum(1 for r in mep_input.rooms if r.room_type in ("wc", "kitchen")) * 2 + 4)
    add_item("Cấp nước", "water_valve", "Van khóa đồng/PPR tổng trục & từng khu WC/Bếp", "D20–D32 + rắc-co", "cái", n_valves)
    add_item("Cấp nước", "ug_tank_m3", "Bể nước ngầm BTCT chống thấm (hoặc bồn ngầm)", water_supply.underground_tank.material_spec, "m³", water_supply.underground_tank.volume_m3)
    add_item("Cấp nước", "roof_tank_1000l", "Bồn nước mái Inox SUS 304 + khung chân + phao điện", water_supply.roof_tank.material_spec, "1.000L", water_supply.roof_tank.volume_l / 1000.0)
    if water_supply.solar_heater.volume_l > 0:
        add_item("Cấp nước", "solar_heater_100l", "Máy nước nóng năng lượng mặt trời (NLMT)", water_supply.solar_heater.material_spec, "100L", water_supply.solar_heater.volume_l / 100.0)
    add_item("Cấp nước", "transfer_pump", "Máy bơm đẩy từ bể ngầm lên bồn mái", water_supply.transfer_pump.model_spec, "bộ", 1)
    if water_supply.booster_pump.required and mep_input.has_booster_pump:
        add_item("Cấp nước", "booster_pump", "Máy bơm tăng áp biến tần chịu nhiệt (bồn mái)", water_supply.booster_pump.model_spec, "bộ", 1)

    # --- 4. THOÁT NƯỚC & BỂ TỰ HOẠI ---
    upvc_len: Dict[int, float] = defaultdict(float)
    for dp in drainage.pipes:
        upvc_len[dp.dn_mm] += dp.length_m * 1.15
    for dn, l_m in sorted(upvc_len.items()):
        p_key = f"upvc_{min(dn, 140)}"
        add_item("Thoát nước & Bể", p_key, f"Ống thoát nước uPVC D{dn} (Class 2/3) + tê/co/y/CO", f"DN{dn} uPVC", "m", l_m)

    n_floor_drains = max(3, sum(int((r.fixtures or {}).get("floor_drain", 0) or 0) for r in mep_input.rooms))
    add_item("Thoát nước & Bể", "floor_drain", "Phễu thu sàn Inox 304 chống hôi", "D60/D90", "cái", n_floor_drains)
    add_item("Thoát nước & Bể", "grease_trap", f"Bẫy tách mỡ Inox bếp ({drainage.grease_trap_l} lít)", "Chống tắc đường ống xám", "bộ", 1)
    add_item(
        "Thoát nước & Bể",
        "septic_tank_m3",
        "Xây dựng Bể tự hoại 3 ngăn (50-25-25%) hoàn thiện",
        f"{drainage.septic_tank.length_m}×{drainage.septic_tank.width_m}×{drainage.septic_tank.total_depth_m}m",
        "m³",
        drainage.septic_tank.volume_useful_m3,
    )

    sub_elec = sum(it.total_vnd for it in items if it.group == "Điện")
    sub_grnd = sum(it.total_vnd for it in items if it.group == "Tiếp địa & Chống sét")
    sub_wat = sum(it.total_vnd for it in items if it.group == "Cấp nước")
    sub_drn = sum(it.total_vnd for it in items if it.group == "Thoát nước & Bể")
    total_vnd = sub_elec + sub_grnd + sub_wat + sub_drn
    area_m2 = max(1.0, mep_input.total_floor_area_m2)

    return MEPBOQResult(
        items=items,
        subtotal_electrical_vnd=sub_elec,
        subtotal_grounding_vnd=sub_grnd,
        subtotal_water_supply_vnd=sub_wat,
        subtotal_drainage_vnd=sub_drn,
        total_mep_vnd=total_vnd,
        cost_per_m2_vnd=int(round(total_vnd / area_m2)),
        summary_metrics={
            "total_wire_m": round(sum(wire_m_by_mm2.values()), 1),
            "total_conduit_m": round(sum(conduit_m_by_dn.values()), 1),
            "total_ppr_m": round(sum(ppr_len.values()), 1),
            "total_upvc_m": round(sum(upvc_len.values()), 1),
            "rcbo_count": rcbo_cnt,
            "mcb_count": mcb_cnt,
            "mccb_count": mccb_cnt,
        },
    )
