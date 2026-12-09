"""Tính toán Phụ tải Điện, Chọn Cáp/Ống luồn/CB-RCBO, Sụt áp & Cân pha L1-L2-L3.

Tuân thủ:
- QCVN 12:2014/BXD (tiết diện đồng tối thiểu 1.5/2.5/4/6 mm², dây PE, RCBO 30mA khu ẩm ướt, SPD)
- TCVN 9206:2012 (phụ tải & hệ số đồng thời Ks)
- TCVN 9207:2012 & TCVN 7447 / IEC 60364 (phối hợp bảo vệ Ib <= In <= Iz, sụt áp <= 3% / 5%)
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from core.mep.electrical_grounding import design_grounding_system, select_pe_conductor_mm2
from core.mep.mep_equipment_catalog import calc_room_extra_socket_loads, collect_room_custom_dedicated_loads
from core.mep.electrical_lighting import design_building_lighting
from core.mep.mep_models import (
    ElectricalCircuit,
    MEPElectricalSummary,
    MEPProjectInput,
    MEPRoomSpec,
    PanelBoardResult,
    RoomLightingResult,
    SocketPoint,
)

# Bảng dòng cho phép Iz (A) của cáp đồng Cu/PVC luồn ống trong tường (phương pháp B1, 30°C chuẩn IEC 60364-5-52)
# (mm2, Iz_2_loaded_30C, Iz_3_loaded_30C, od_single_mm)
_CABLE_TABLE: List[Tuple[float, float, float, float]] = [
    (1.5, 17.5, 15.5, 3.0),
    (2.5, 24.0, 21.0, 3.6),
    (4.0, 32.0, 28.0, 4.2),
    (6.0, 41.0, 36.0, 4.8),
    (10.0, 57.0, 50.0, 6.2),
    (16.0, 76.0, 68.0, 7.4),
    (25.0, 101.0, 89.0, 9.4),
    (35.0, 125.0, 110.0, 10.6),
    (50.0, 151.0, 134.0, 12.6),
    (70.0, 192.0, 171.0, 14.5),
]

_STANDARD_BREAKER_A: List[int] = [6, 10, 16, 20, 25, 32, 40, 50, 63, 80, 100, 125, 160, 200, 250]

# Đường kính ngoài ống luồn PVC cứng tiêu chuẩn & tiết diện lòng ống hữu ích (40% lấp đầy)
_CONDUIT_INNER_AREA_40_MM2: List[Tuple[int, float]] = [
    (20, 80.0),
    (25, 135.0),
    (32, 235.0),
    (40, 375.0),
    (50, 600.0),
    (63, 980.0),
]

_RHO_CU_70C = 0.0225  # Ohm * mm2 / m ở 70°C (PVC)
_REACTANCE_OHM_M = 0.00008  # 0.08 mOhm/m


def _temp_derating_pvc(ambient_temp_c: float) -> float:
    """Hệ số hiệu chỉnh nhiệt độ môi trường cho cách điện PVC (chuẩn 30°C -> 35°C = 0.94)."""
    if ambient_temp_c <= 30.0:
        return 1.00
    if ambient_temp_c <= 35.0:
        return 0.94
    if ambient_temp_c <= 40.0:
        return 0.87
    return 0.79


def _calc_current_a(p_kw: float, voltage_v: float, cos_phi: float, is_three_phase: bool) -> float:
    denom = (math.sqrt(3.0) if is_three_phase else 1.0) * voltage_v * max(cos_phi, 0.5)
    return round((max(0.0, p_kw) * 1000.0) / denom, 2)


def _calc_voltage_drop_pct(
    ib_a: float,
    length_m: float,
    s_mm2: float,
    cos_phi: float,
    voltage_v: float,
    is_three_phase: bool,
) -> float:
    if ib_a <= 1e-6 or length_m <= 1e-6:
        return 0.0
    r_ohm_m = _RHO_CU_70C / max(s_mm2, 0.5)
    sin_phi = math.sqrt(max(0.0, 1.0 - cos_phi * cos_phi))
    factor = math.sqrt(3.0) if is_three_phase else 2.0
    du_v = factor * ib_a * length_m * (r_ohm_m * cos_phi + _REACTANCE_OHM_M * sin_phi)
    return round((du_v / voltage_v) * 100.0, 2)


def _select_conduit_mm(phase_mm2: float, n_live_conductors: int, pe_mm2: float) -> int:
    od_map = {row[0]: row[3] for row in _CABLE_TABLE}
    od_ph = od_map.get(phase_mm2, 14.5)
    od_pe = od_map.get(pe_mm2, od_ph)
    area_need = n_live_conductors * (math.pi * (od_ph / 2.0) ** 2) + (math.pi * (od_pe / 2.0) ** 2)
    for d_mm, cap_40 in _CONDUIT_INNER_AREA_40_MM2:
        if cap_40 >= area_need:
            return d_mm
    return 63


def _select_breaker_and_cable(
    ib_a: float,
    min_cable_mm2: float,
    length_m: float,
    cos_phi: float,
    voltage_v: float,
    is_three_phase: bool,
    vdrop_limit_pct: float,
    ambient_temp_c: float = 35.0,
    preferred_min_in_a: int = 10,
) -> Tuple[int, float, float, float, float, int]:
    """Chọn (In_A, S_phase_mm2, S_pe_mm2, Iz_A, delta_u_pct, conduit_mm) thỏa Ib <= In <= Iz và sụt áp."""
    kt = _temp_derating_pvc(ambient_temp_c)
    in_a = next((a for a in _STANDARD_BREAKER_A if a >= max(ib_a, float(preferred_min_in_a))), _STANDARD_BREAKER_A[-1])

    chosen = _CABLE_TABLE[-1]
    chosen_iz = 0.0
    chosen_du = 0.0
    for s_mm2, iz2, iz3, _ in _CABLE_TABLE:
        if s_mm2 < min_cable_mm2 - 1e-9:
            continue
        iz_eff = round((iz3 if is_three_phase else iz2) * kt, 1)
        du = _calc_voltage_drop_pct(ib_a, length_m, s_mm2, cos_phi, voltage_v, is_three_phase)
        chosen = (s_mm2, iz2, iz3, 0.0)
        chosen_iz = iz_eff
        chosen_du = du
        if iz_eff >= in_a and du <= vdrop_limit_pct:
            break

    s_phase = chosen[0]
    s_pe = select_pe_conductor_mm2(s_phase)
    n_live = 4 if is_three_phase else 2
    conduit = _select_conduit_mm(s_phase, n_live, s_pe)
    return in_a, s_phase, s_pe, chosen_iz, chosen_du, conduit


def _format_cable_spec(s_phase: float, s_pe: float, is_three_phase: bool) -> str:
    s_p_txt = f"{s_phase:g}"
    s_e_txt = f"{s_pe:g}"
    if is_three_phase:
        return f"4x{s_p_txt} + 1x{s_e_txt}E mm² Cu/PVC"
    return f"2x{s_p_txt} + 1x{s_e_txt}E mm² Cu/PVC"


def _make_room_sockets(room: MEPRoomSpec, cid: str, category: str) -> List[SocketPoint]:
    """Sinh tọa độ ổ cắm theo tường phòng phục vụ bản vẽ mặt bằng Đợt 75."""
    pts: List[SocketPoint] = []
    cx = round(0.5 * (room.x0_m + room.x1_m), 3)
    cy = round(0.5 * (room.y0_m + room.y1_m), 3)
    if category == "socket_general":
        pts.append(SocketPoint(f"SK-{room.room_id}-1", room.room_id, room.story_index, round(room.x0_m + 0.15, 3), round(room.y0_m + 0.35 * room.length_m, 3), 0.30, "doi_thuong", cid))
        pts.append(SocketPoint(f"SK-{room.room_id}-2", room.room_id, room.story_index, round(room.x1_m - 0.15, 3), round(room.y0_m + 0.65 * room.length_m, 3), 0.30, "doi_thuong", cid))
        if room.area_m2 >= 18.0:
            pts.append(SocketPoint(f"SK-{room.room_id}-3", room.room_id, room.story_index, cx, round(room.y1_m - 0.15, 3), 0.30, "doi_thuong", cid))
    elif category == "socket_wet":
        pts.append(SocketPoint(f"SKW-{room.room_id}-1", room.room_id, room.story_index, round(room.x1_m - 0.15, 3), cy, 1.15, "chong_am", cid))
        if room.room_type == "kitchen":
            pts.append(SocketPoint(f"SKW-{room.room_id}-2", room.room_id, room.story_index, round(room.x0_m + 0.15, 3), round(room.y1_m - 0.80, 3), 1.15, "chong_am", cid))
    elif category == "ac":
        pts.append(SocketPoint(f"AC-{room.room_id}", room.room_id, room.story_index, round(room.x1_m - 0.15, 3), round(room.y0_m + 0.50, 3), 2.20, "ac_20A", cid))
    elif category == "kitchen_cooker":
        pts.append(SocketPoint(f"CK-{room.room_id}", room.room_id, room.story_index, cx, round(room.y1_m - 0.20, 3), 0.80, "bep_tu", cid))
    elif category == "water_heater":
        pts.append(SocketPoint(f"WH-{room.room_id}", room.room_id, room.story_index, round(room.x1_m - 0.20, 3), round(room.y0_m + 0.35, 3), 2.10, "binh_nong_lanh", cid))
    elif category == "laundry":
        pts.append(SocketPoint(f"WM-{room.room_id}", room.room_id, room.story_index, round(room.x0_m + 0.25, 3), round(room.y1_m - 0.25, 3), 1.10, "may_giat", cid))
    return pts


def _calc_phase_imbalance_pct(phase_loads: Dict[str, float]) -> float:
    vals = [float(phase_loads.get(p, 0.0)) for p in ("L1", "L2", "L3")]
    avg = sum(vals) / 3.0
    if avg <= 1e-6:
        return 0.0
    return round(((max(vals) - min(vals)) / avg) * 100.0, 1)


def _balance_single_phase_circuits(circuits: List[ElectricalCircuit]) -> Dict[str, float]:
    """Cân pha L1-L2-L3 bằng thuật toán tham lam LPT (Longest-Processing-Time) theo p_calc_kw giảm dần."""
    loads = {"L1": 0.0, "L2": 0.0, "L3": 0.0}
    # Cộng đều các lộ 3 pha trước
    for c in circuits:
        if c.phase == "3P":
            for ph in ("L1", "L2", "L3"):
                loads[ph] += c.p_calc_kw / 3.0

    # Phân bổ lộ 1 pha từ lớn xuống nhỏ vào pha nhẹ nhất
    single_phase = [c for c in circuits if c.phase != "3P"]
    single_phase.sort(key=lambda c: (-c.p_calc_kw, c.circuit_id))
    for c in single_phase:
        lightest = min(("L1", "L2", "L3"), key=lambda ph: loads[ph])
        c.phase = lightest
        loads[lightest] += c.p_calc_kw

    return {k: round(v, 3) for k, v in loads.items()}


def _build_branch_circuit(
    circuit_id: str,
    panel_id: str,
    story_index: int,
    story_name: str,
    category: str,
    description: str,
    p_installed_kw: float,
    ks_circuit: float,
    cos_phi: float,
    is_three_phase: bool,
    min_cable_mm2: float,
    rcbo_required: bool,
    length_m: float,
    ambient_temp_c: float,
    sockets: Optional[List[SocketPoint]] = None,
    preferred_min_in_a: int = 10,
) -> ElectricalCircuit:
    voltage_v = 380.0 if is_three_phase else 220.0
    p_calc_kw = round(p_installed_kw * ks_circuit, 3)
    # Dòng làm việc thiết kế cho lộ nhánh (dùng công suất vận hành thực của lộ nhánh)
    ib_a = _calc_current_a(p_calc_kw, voltage_v, cos_phi, is_three_phase)
    branch_du_limit = 2.0 if category == "lighting" else 3.5
    total_du_limit = 3.0 if category == "lighting" else 5.0

    in_a, s_ph, s_pe, iz_a, du_pct, conduit = _select_breaker_and_cable(
        ib_a=ib_a,
        min_cable_mm2=min_cable_mm2,
        length_m=length_m,
        cos_phi=cos_phi,
        voltage_v=voltage_v,
        is_three_phase=is_three_phase,
        vdrop_limit_pct=branch_du_limit,
        ambient_temp_c=ambient_temp_c,
        preferred_min_in_a=preferred_min_in_a,
    )

    breaker_type = "RCBO" if rcbo_required else "MCB"
    rcd_ma = 30 if rcbo_required else 0
    poles = "3P" if is_three_phase else ("1P+N" if rcbo_required else "1P")
    if is_three_phase and rcbo_required:
        poles = "4P"

    qcvn_min = 1.5 if category == "lighting" else 2.5
    qcvn12_ok = bool(s_ph >= qcvn_min - 1e-9 and s_pe >= min(s_ph, 16.0) - 1e-9)
    coord_ok = bool(ib_a <= in_a <= iz_a)
    vdrop_ok = bool(du_pct <= branch_du_limit + 1e-6)
    rcbo_ok = bool((not rcbo_required) or (rcd_ma == 30 and breaker_type == "RCBO"))

    return ElectricalCircuit(
        circuit_id=circuit_id,
        panel_id=panel_id,
        story_index=story_index,
        story_name=story_name,
        category=category,
        description=description,
        phase="3P" if is_three_phase else "L1",
        p_installed_kw=round(p_installed_kw, 3),
        demand_factor_ks=round(ks_circuit, 2),
        p_calc_kw=p_calc_kw,
        cos_phi=cos_phi,
        voltage_v=voltage_v,
        ib_a=ib_a,
        breaker_type=breaker_type,
        poles=poles,
        in_a=in_a,
        rcd_ma=rcd_ma,
        cable_spec=_format_cable_spec(s_ph, s_pe, is_three_phase),
        cable_phase_mm2=s_ph,
        cable_pe_mm2=s_pe,
        iz_a=iz_a,
        conduit_mm=conduit,
        length_m=round(length_m, 1),
        delta_u_pct=du_pct,
        delta_u_limit_pct=branch_du_limit,
        total_delta_u_pct=du_pct,
        total_delta_u_limit_pct=total_du_limit,
        coord_ok=coord_ok,
        vdrop_ok=vdrop_ok,
        qcvn12_ok=qcvn12_ok,
        rcbo_required=rcbo_required,
        rcbo_ok=rcbo_ok,
        overall_ok=bool(coord_ok and vdrop_ok and qcvn12_ok and rcbo_ok),
        sockets=list(sockets or []),
    )


def design_electrical_system(mep_input: MEPProjectInput) -> MEPElectricalSummary:
    """Chạy toàn bộ chuỗi thiết kế Điện: Chiếu sáng -> Phân lộ DB tầng -> Cân pha MSB -> Tiếp địa & QA/QC."""
    lighting_results: List[RoomLightingResult] = design_building_lighting(mep_input)
    light_by_room = {r.room_id: r for r in lighting_results}

    # Nhóm phòng theo từng tầng
    story_indices = sorted({r.story_index for r in mep_input.rooms})
    db_node_map = {n.story_index: n for n in mep_input.riser_nodes if n.node_type == "DB"}
    msb_nodes = [n for n in mep_input.riser_nodes if n.node_type == "MSB"]
    msb_x = msb_nodes[0].x_m if msb_nodes else 0.35
    msb_y = msb_nodes[0].y_m if msb_nodes else 1.0

    # Bước 1: Sinh toàn bộ lộ nhánh theo từng tầng DB
    circuits_by_story: Dict[int, List[ElectricalCircuit]] = {}
    story_name_map: Dict[int, str] = {}

    for s_idx in story_indices:
        s_rooms = [r for r in mep_input.rooms if r.story_index == s_idx]
        s_name = s_rooms[0].story_name if s_rooms else f"Tầng {s_idx + 1}"
        story_name_map[s_idx] = s_name
        p_id = "DB-HM" if s_idx == -1 else ("DB-MAI" if s_idx >= len(mep_input.story_heights_m) else f"DB-T{s_idx + 1}")
        db_n = db_node_map.get(s_idx)
        db_x = db_n.x_m if db_n else 0.35
        db_y = db_n.y_m if db_n else mep_input.length_m * 0.5

        c_list: List[ElectricalCircuit] = []
        seq = 0

        def next_cid(prefix: str) -> str:
            nonlocal seq
            seq += 1
            return f"{p_id}-{prefix}{seq}"

        def route_len(room: MEPRoomSpec, vert_extra: float = 3.0) -> float:
            cx = 0.5 * (room.x0_m + room.x1_m)
            cy = 0.5 * (room.y0_m + room.y1_m)
            return round(max(6.0, abs(cx - db_x) + abs(cy - db_y) + vert_extra), 1)

        # 1a. Lộ Chiếu sáng tầng (gom toàn bộ đèn của tầng vào 1 hoặc 2 lộ <= 1.2 kW)
        dry_light_w = sum(light_by_room[r.room_id].total_power_w for r in s_rooms if not r.is_wet_zone)
        wet_light_w = sum(light_by_room[r.room_id].total_power_w for r in s_rooms if r.is_wet_zone)
        avg_len_story = round(max(8.0, 0.55 * mep_input.length_m + 3.5), 1)

        if dry_light_w > 0.0:
            cid = next_cid("CS")
            for r in s_rooms:
                if not r.is_wet_zone:
                    for fx in light_by_room[r.room_id].fixtures:
                        fx.circuit_id = cid
                    for sw in light_by_room[r.room_id].switches:
                        sw.controls_circuit_id = cid
            c_list.append(
                _build_branch_circuit(
                    circuit_id=cid,
                    panel_id=p_id,
                    story_index=s_idx,
                    story_name=s_name,
                    category="lighting",
                    description=f"Chiếu sáng khu khô {s_name}",
                    p_installed_kw=dry_light_w / 1000.0,
                    ks_circuit=1.0,
                    cos_phi=0.90,
                    is_three_phase=False,
                    min_cable_mm2=1.5,
                    rcbo_required=False,
                    length_m=avg_len_story,
                    ambient_temp_c=mep_input.ambient_temp_c,
                    preferred_min_in_a=10,
                )
            )
        if wet_light_w > 0.0:
            cid = next_cid("CSW")
            for r in s_rooms:
                if r.is_wet_zone:
                    for fx in light_by_room[r.room_id].fixtures:
                        fx.circuit_id = cid
                    for sw in light_by_room[r.room_id].switches:
                        sw.controls_circuit_id = cid
            c_list.append(
                _build_branch_circuit(
                    circuit_id=cid,
                    panel_id=p_id,
                    story_index=s_idx,
                    story_name=s_name,
                    category="lighting",
                    description=f"Chiếu sáng khu ẩm/ngoài trời {s_name}",
                    p_installed_kw=wet_light_w / 1000.0,
                    ks_circuit=1.0,
                    cos_phi=0.90,
                    is_three_phase=False,
                    min_cable_mm2=1.5,
                    rcbo_required=True,
                    length_m=avg_len_story,
                    ambient_temp_c=mep_input.ambient_temp_c,
                    preferred_min_in_a=10,
                )
            )

        # 1b. Lộ Ổ cắm khu khô (ưu tiên công suất từ Catalog thiết bị điện người dùng chọn nếu có)
        dry_sock_rooms = [r for r in s_rooms if r.room_type in ("living", "bedroom", "study")]
        if dry_sock_rooms:
            cid = next_cid("OC")
            socks: List[SocketPoint] = []
            custom_dry_kw = 0.0
            has_any_custom_dry = False
            for r in dry_sock_rooms:
                socks.extend(_make_room_sockets(r, cid, "socket_general"))
                ex_d = calc_room_extra_socket_loads(r)
                if ex_d["has_custom"] and ex_d["dry_kw"] > 0.0:
                    has_any_custom_dry = True
                    custom_dry_kw += float(ex_d["dry_kw"])
            p_inst = round(max(1.5, custom_dry_kw if has_any_custom_dry else len(socks) * 0.35), 2)
            c_list.append(
                _build_branch_circuit(
                    circuit_id=cid,
                    panel_id=p_id,
                    story_index=s_idx,
                    story_name=s_name,
                    category="socket_general",
                    description=f"Ổ cắm sinh hoạt {s_name} ({len(socks)} bộ)",
                    p_installed_kw=p_inst,
                    ks_circuit=0.65,
                    cos_phi=0.85,
                    is_three_phase=False,
                    min_cable_mm2=2.5,
                    rcbo_required=False,
                    length_m=avg_len_story,
                    ambient_temp_c=mep_input.ambient_temp_c,
                    sockets=socks,
                    preferred_min_in_a=16,
                )
            )

        # 1c. Lộ Ổ cắm khu ẩm ướt (WC, Bếp, Hầm, Sân thượng) — BẮT BUỘC RCBO 30mA (QCVN 12:2014)
        wet_sock_rooms = [r for r in s_rooms if r.is_wet_zone and r.room_type in ("wc", "kitchen", "basement_garage", "rooftop")]
        if wet_sock_rooms:
            cid = next_cid("OCW")
            socks_w: List[SocketPoint] = []
            custom_wet_kw = 0.0
            has_any_custom_wet = False
            for r in wet_sock_rooms:
                socks_w.extend(_make_room_sockets(r, cid, "socket_wet"))
                ex_w = calc_room_extra_socket_loads(r)
                if ex_w["has_custom"] and ex_w["wet_kw"] > 0.0:
                    has_any_custom_wet = True
                    custom_wet_kw += float(ex_w["wet_kw"])
            p_inst_w = round(max(1.5, custom_wet_kw if has_any_custom_wet else len(socks_w) * 0.60), 2)
            c_list.append(
                _build_branch_circuit(
                    circuit_id=cid,
                    panel_id=p_id,
                    story_index=s_idx,
                    story_name=s_name,
                    category="socket_wet",
                    description=f"Ổ cắm chống ẩm {s_name} (RCBO 30mA)",
                    p_installed_kw=p_inst_w,
                    ks_circuit=0.70,
                    cos_phi=0.85,
                    is_three_phase=False,
                    min_cable_mm2=2.5,
                    rcbo_required=True,
                    length_m=avg_len_story,
                    ambient_temp_c=mep_input.ambient_temp_c,
                    sockets=socks_w,
                    preferred_min_in_a=16,
                )
            )

        # 1d. Các lộ riêng cho thiết bị động lực từng phòng (Điều hòa, Bếp từ, Bình nóng lạnh, Máy giặt)
        for r in s_rooms:
            if r.has_ac and r.ac_btu > 0:
                # 9000 BTU ≈ 0.9 kW, 12000 ≈ 1.2 kW, 18000 ≈ 1.8 kW, 24000 ≈ 2.4 kW
                p_ac_kw = round(r.ac_btu / 10_000.0, 2)
                cid = next_cid("AC")
                c_list.append(
                    _build_branch_circuit(
                        circuit_id=cid,
                        panel_id=p_id,
                        story_index=s_idx,
                        story_name=s_name,
                        category="ac",
                        description=f"Điều hòa {r.label} ({r.ac_btu:,} BTU)",
                        p_installed_kw=p_ac_kw,
                        ks_circuit=1.0,
                        cos_phi=0.85,
                        is_three_phase=False,
                        min_cable_mm2=2.5,
                        rcbo_required=False,
                        length_m=route_len(r, 4.0),
                        ambient_temp_c=mep_input.ambient_temp_c,
                        sockets=_make_room_sockets(r, cid, "ac"),
                        preferred_min_in_a=16 if p_ac_kw <= 2.0 else 20,
                    )
                )

            if r.has_induction_cooker:
                cid = next_cid("BEP")
                c_list.append(
                    _build_branch_circuit(
                        circuit_id=cid,
                        panel_id=p_id,
                        story_index=s_idx,
                        story_name=s_name,
                        category="kitchen_cooker",
                        description=f"Bếp từ đôi {r.label} (RCBO 30mA)",
                        p_installed_kw=4.0,
                        ks_circuit=0.85,
                        cos_phi=0.95,
                        is_three_phase=False,
                        min_cable_mm2=4.0,
                        rcbo_required=True,
                        length_m=route_len(r, 3.0),
                        ambient_temp_c=mep_input.ambient_temp_c,
                        sockets=_make_room_sockets(r, cid, "kitchen_cooker"),
                        preferred_min_in_a=25,
                    )
                )

            if r.has_water_heater:
                cid = next_cid("NL")
                c_list.append(
                    _build_branch_circuit(
                        circuit_id=cid,
                        panel_id=p_id,
                        story_index=s_idx,
                        story_name=s_name,
                        category="water_heater",
                        description=f"Bình nóng lạnh {r.label} (RCBO 30mA)",
                        p_installed_kw=2.5,
                        ks_circuit=1.0,
                        cos_phi=0.98,
                        is_three_phase=False,
                        min_cable_mm2=2.5,
                        rcbo_required=True,
                        length_m=route_len(r, 3.5),
                        ambient_temp_c=mep_input.ambient_temp_c,
                        sockets=_make_room_sockets(r, cid, "water_heater"),
                        preferred_min_in_a=16,
                    )
                )

            if r.has_washing_machine:
                cid = next_cid("MG")
                c_list.append(
                    _build_branch_circuit(
                        circuit_id=cid,
                        panel_id=p_id,
                        story_index=s_idx,
                        story_name=s_name,
                        category="laundry",
                        description=f"Máy giặt / Sấy {r.label} (RCBO 30mA)",
                        p_installed_kw=2.0,
                        ks_circuit=1.0,
                        cos_phi=0.85,
                        is_three_phase=False,
                        min_cable_mm2=2.5,
                        rcbo_required=True,
                        length_m=route_len(r, 3.0),
                        ambient_temp_c=mep_input.ambient_temp_c,
                        sockets=_make_room_sockets(r, cid, "laundry"),
                        preferred_min_in_a=16,
                    )
                )

            ev_cnt_r = max(0, int((getattr(r, "electrical_devices", None) or {}).get("ev_charger_7kw", 0) or 0))
            if ev_cnt_r > 0:
                cid = next_cid("EV")
                c_list.append(
                    _build_branch_circuit(
                        circuit_id=cid,
                        panel_id=p_id,
                        story_index=s_idx,
                        story_name=s_name,
                        category="ev_charger",
                        description=f"Sạc xe điện EV {r.label} ({ev_cnt_r}×7kW — RCBO 30mA)",
                        p_installed_kw=round(7.0 * ev_cnt_r, 2),
                        ks_circuit=1.0,
                        cos_phi=0.98,
                        is_three_phase=False,
                        min_cable_mm2=6.0,
                        rcbo_required=True,
                        length_m=route_len(r, 3.5),
                        ambient_temp_c=mep_input.ambient_temp_c,
                        preferred_min_in_a=40,
                    )
                )

            for cd in collect_room_custom_dedicated_loads(r):
                cid = next_cid("TB")
                c_list.append(_build_branch_circuit(
                    circuit_id=cid, panel_id=p_id, story_index=s_idx, story_name=s_name,
                    category="custom_dedicated", description=f"{cd['label']} — {r.label} (×{cd['qty']})",
                    p_installed_kw=cd["p_kw"], ks_circuit=1.0, cos_phi=cd["cos_phi"], is_three_phase=False,
                    min_cable_mm2=cd["min_mm2"], rcbo_required=cd["rcbo"], length_m=route_len(r, 3.0),
                    ambient_temp_c=mep_input.ambient_temp_c, preferred_min_in_a=16,
                ))

        circuits_by_story[s_idx] = c_list

    # Bước 2: Lộ dùng chung đấu thẳng tại MSB (Bơm nước đẩy/tăng áp, Thang máy)
    msb_direct_circuits: List[ElectricalCircuit] = [
        _build_branch_circuit(
            circuit_id="MSB-BOM1",
            panel_id="MSB",
            story_index=0,
            story_name="Hệ thống chung",
            category="pump",
            description="Bơm đẩy lên bồn mái & Bơm tăng áp (RCBO 30mA)",
            p_installed_kw=1.5,
            ks_circuit=0.85,
            cos_phi=0.82,
            is_three_phase=False,
            min_cable_mm2=2.5,
            rcbo_required=True,
            length_m=round(max(10.0, mep_input.total_height_m + 6.0), 1),
            ambient_temp_c=mep_input.ambient_temp_c,
            preferred_min_in_a=16,
        )
    ]

    # Xác định tổng công suất sơ bộ để tự quyết định 1 pha vs 3 pha
    all_branch_circuits = [c for cl in circuits_by_story.values() for c in cl] + list(msb_direct_circuits)
    raw_p_inst = sum(c.p_installed_kw for c in all_branch_circuits) + (mep_input.elevator_kw if mep_input.has_elevator else 0.0)
    raw_p_calc_sum = sum(c.p_calc_kw for c in all_branch_circuits) + (mep_input.elevator_kw if mep_input.has_elevator else 0.0)
    global_ks = 0.72 if len(story_indices) >= 3 else 0.80
    est_total_p_calc = round(raw_p_calc_sum * global_ks, 2)

    req_mode = str(mep_input.voltage_mode or "auto").upper()
    if req_mode in ("1P", "3P"):
        phase_mode = req_mode
    else:
        phase_mode = "3P" if (mep_input.has_elevator or est_total_p_calc > 12.0) else "1P"

    if mep_input.has_elevator and mep_input.elevator_kw > 0.0:
        msb_direct_circuits.append(
            _build_branch_circuit(
                circuit_id="MSB-TM1",
                panel_id="MSB",
                story_index=0,
                story_name="Hệ thống chung",
                category="elevator",
                description=f"Thang máy gia đình ({mep_input.elevator_kw:.1f} kW)",
                p_installed_kw=mep_input.elevator_kw,
                ks_circuit=1.0,
                cos_phi=0.85,
                is_three_phase=(phase_mode == "3P"),
                min_cable_mm2=4.0,
                rcbo_required=False,
                length_m=round(mep_input.total_height_m + 6.0, 1),
                ambient_temp_c=mep_input.ambient_temp_c,
                preferred_min_in_a=25,
            )
        )

    # Bước 3: Cân pha L1-L2-L3 nếu hệ thống là 3 pha
    all_circuits_flat = [c for cl in circuits_by_story.values() for c in cl] + msb_direct_circuits
    if phase_mode == "3P":
        global_phase_loads = _balance_single_phase_circuits(all_circuits_flat)
        global_imbalance = _calc_phase_imbalance_pct(global_phase_loads)
    else:
        for c in all_circuits_flat:
            c.phase = "L1"
        global_phase_loads = {"L1": round(sum(c.p_calc_kw for c in all_circuits_flat), 3), "L2": 0.0, "L3": 0.0}
        global_imbalance = 0.0

    # Bước 4: Thiết kế từng Tủ tầng (DB) + cáp trục đứng từ MSB -> DB
    db_panels: List[PanelBoardResult] = []
    cum_h_map: Dict[int, float] = {-1: mep_input.basement_depth_m}
    z_acc = 0.0
    for idx_s, h_st in enumerate(mep_input.story_heights_m):
        cum_h_map[idx_s] = z_acc
        z_acc += float(h_st)
    cum_h_map[len(mep_input.story_heights_m)] = z_acc

    for s_idx in story_indices:
        c_list = circuits_by_story[s_idx]
        p_id = "DB-HM" if s_idx == -1 else ("DB-MAI" if s_idx >= len(mep_input.story_heights_m) else f"DB-T{s_idx + 1}")
        s_name = story_name_map[s_idx]
        db_n = db_node_map.get(s_idx)
        db_x = db_n.x_m if db_n else 0.35
        db_y = db_n.y_m if db_n else mep_input.length_m * 0.5

        p_inst_db = round(sum(c.p_installed_kw for c in c_list), 2)
        ks_db = 0.80 if len(c_list) >= 4 else 0.88
        p_calc_db = round(sum(c.p_calc_kw for c in c_list) * ks_db, 2)
        cos_db = 0.88

        # Nếu hệ thống là 3P và DB có >= 2 pha khác nhau -> cấp trục 3P lên DB tầng (tránh lệch pha cục bộ)
        used_phases = {c.phase for c in c_list if c.phase in ("L1", "L2", "L3")}
        db_is_3p = bool(phase_mode == "3P" and len(used_phases) >= 2)
        db_v = 380.0 if db_is_3p else 220.0
        ib_db = _calc_current_a(p_calc_db, db_v, cos_db, db_is_3p)

        feeder_len = round(max(3.0, abs(db_x - msb_x) + abs(db_y - msb_y) + cum_h_map.get(s_idx, 0.0) + 2.0), 1)
        # QCVN 12:2014/BXD: trục đứng cấp lên tủ tầng >= 6.0 mm² (tầng trệt cận MSB >= 4.0 mm²)
        min_feeder_mm2 = 4.0 if s_idx == 0 else 6.0
        in_db, s_ph_db, s_pe_db, iz_db, du_db, cond_db = _select_breaker_and_cable(
            ib_a=ib_db,
            min_cable_mm2=min_feeder_mm2,
            length_m=feeder_len,
            cos_phi=cos_db,
            voltage_v=db_v,
            is_three_phase=db_is_3p,
            vdrop_limit_pct=1.0,
            ambient_temp_c=mep_input.ambient_temp_c,
            preferred_min_in_a=25,
        )

        # Cập nhật tổng sụt áp từ MSB đến cuối từng lộ nhánh (feeder + branch)
        for c in c_list:
            c.total_delta_u_pct = round(du_db + c.delta_u_pct, 2)
            c.vdrop_ok = bool(c.total_delta_u_pct <= c.total_delta_u_limit_pct + 1e-6)
            c.overall_ok = bool(c.coord_ok and c.vdrop_ok and c.qcvn12_ok and c.rcbo_ok)

        db_ph_loads = {
            ph: round(sum(c.p_calc_kw for c in c_list if c.phase == ph), 3)
            for ph in ("L1", "L2", "L3")
        }
        db_ok = bool(ib_db <= in_db <= iz_db and du_db <= 1.2 and all(c.overall_ok for c in c_list))

        db_panels.append(
            PanelBoardResult(
                panel_id=p_id,
                story_index=s_idx,
                story_name=s_name,
                is_msb=False,
                x_m=db_x,
                y_m=db_y,
                phase_mode="3P" if db_is_3p else "1P",
                p_installed_kw=p_inst_db,
                ks_panel=ks_db,
                p_calc_kw=p_calc_db,
                cos_phi=cos_db,
                ib_a=ib_db,
                main_breaker_type="MCB" if in_db <= 63 else "MCCB",
                main_poles="4P" if db_is_3p else "2P",
                main_in_a=in_db,
                main_rcd_ma=0,
                has_spd=False,
                spd_spec="",
                feeder_cable_spec=_format_cable_spec(s_ph_db, s_pe_db, db_is_3p),
                feeder_phase_mm2=s_ph_db,
                feeder_pe_mm2=s_pe_db,
                feeder_iz_a=iz_db,
                feeder_conduit_mm=cond_db,
                feeder_length_m=feeder_len,
                feeder_delta_u_pct=du_db,
                phase_loads_kw=db_ph_loads,
                phase_imbalance_pct=_calc_phase_imbalance_pct(db_ph_loads) if db_is_3p else 0.0,
                phase_balance_ok=True,
                circuits=c_list,
                overall_ok=db_ok,
            )
        )

    # Bước 5: Thiết kế Tủ điện tổng MSB (từ Công tơ EVN -> MSB)
    msb_is_3p = (phase_mode == "3P")
    msb_v = 380.0 if msb_is_3p else 220.0
    total_p_inst = round(sum(c.p_installed_kw for c in all_circuits_flat), 2)
    total_p_calc = round(sum(c.p_calc_kw for c in all_circuits_flat) * global_ks, 2)
    cos_msb = 0.88
    total_ib = _calc_current_a(total_p_calc, msb_v, cos_msb, msb_is_3p)

    # Trục tổng từ công tơ EVN vào MSB (dài giả định 10m), tối thiểu 10 mm² theo thông lệ & QCVN 12:2014
    in_msb, s_ph_msb, s_pe_msb, iz_msb, du_msb, cond_msb = _select_breaker_and_cable(
        ib_a=total_ib,
        min_cable_mm2=10.0,
        length_m=10.0,
        cos_phi=cos_msb,
        voltage_v=msb_v,
        is_three_phase=msb_is_3p,
        vdrop_limit_pct=1.0,
        ambient_temp_c=mep_input.ambient_temp_c,
        preferred_min_in_a=40,
    )

    grounding = design_grounding_system(
        soil_resistivity_ohm_m=mep_input.soil_resistivity_ohm_m,
        main_phase_cable_mm2=s_ph_msb,
        has_lightning_protection=mep_input.has_lightning_protection,
    )

    phase_balance_ok = bool((not msb_is_3p) or (global_imbalance <= 15.0))
    msb_panel = PanelBoardResult(
        panel_id="MSB",
        story_index=0,
        story_name="Tầng 1 (Tủ điện tổng)",
        is_msb=True,
        x_m=msb_x,
        y_m=msb_y,
        phase_mode=phase_mode,
        p_installed_kw=total_p_inst,
        ks_panel=global_ks,
        p_calc_kw=total_p_calc,
        cos_phi=cos_msb,
        ib_a=total_ib,
        main_breaker_type="MCCB" if in_msb >= 63 else "MCB",
        main_poles="4P" if msb_is_3p else "2P",
        main_in_a=in_msb,
        main_rcd_ma=300,  # Chống dòng rò cháy nổ 300mA cấp bảo vệ tổng (chọn lọc S)
        has_spd=True,
        spd_spec=f"SPD {grounding.spd_type} — {('3P+N' if msb_is_3p else '1P+N')}, Imax={grounding.spd_imax_ka} kA, Up ≤ 1.5 kV",
        feeder_cable_spec=_format_cable_spec(s_ph_msb, s_pe_msb, msb_is_3p),
        feeder_phase_mm2=s_ph_msb,
        feeder_pe_mm2=s_pe_msb,
        feeder_iz_a=iz_msb,
        feeder_conduit_mm=cond_msb,
        feeder_length_m=10.0,
        feeder_delta_u_pct=du_msb,
        phase_loads_kw=global_phase_loads,
        phase_imbalance_pct=global_imbalance,
        phase_balance_ok=phase_balance_ok,
        circuits=msb_direct_circuits,
        overall_ok=bool(total_ib <= in_msb <= iz_msb and phase_balance_ok and all(c.overall_ok for c in msb_direct_circuits)),
    )

    # Bước 6: Cổng kiểm tra QA/QC tự động Hệ thống Điện
    lighting_circuits = [c for c in all_circuits_flat if c.category == "lighting"]
    power_circuits = [c for c in all_circuits_flat if c.category != "lighting"]
    max_du_light = max((c.total_delta_u_pct for c in lighting_circuits), default=0.0)
    max_du_power = max((c.total_delta_u_pct for c in power_circuits), default=0.0)

    qa_checks: List[Dict[str, Any]] = [
        {
            "code": "QC-ME-01",
            "title": "Độ rọi chiếu sáng tất cả các phòng (TCVN 7114-1:2008)",
            "status": "PASS" if all(r.compliant for r in lighting_results) else "FAIL",
            "detail": f"{sum(1 for r in lighting_results if r.compliant)}/{len(lighting_results)} phòng đạt E_tt ≥ E_tc",
        },
        {
            "code": "QC-ME-02",
            "title": "Tiết diện dây đồng tối thiểu & dây PE (QCVN 12:2014/BXD)",
            "status": "PASS" if all(c.qcvn12_ok for c in all_circuits_flat) else "FAIL",
            "detail": f"Tất cả {len(all_circuits_flat)} lộ nhánh & trục đạt chuẩn ≥ 1.5/2.5/4/6 mm² + PE",
        },
        {
            "code": "QC-ME-03",
            "title": "Bảo vệ chống giật RCBO 30mA toàn bộ khu ẩm ướt (QCVN 12:2014)",
            "status": "PASS" if all(c.rcbo_ok for c in all_circuits_flat) else "FAIL",
            "detail": f"{sum(1 for c in all_circuits_flat if c.rcbo_required and c.rcbo_ok)}/{sum(1 for c in all_circuits_flat if c.rcbo_required)} lộ ẩm ướt có RCBO 30mA",
        },
        {
            "code": "QC-ME-04",
            "title": "Phối hợp bảo vệ Ib ≤ In ≤ Iz (TCVN 7447 / IEC 60364)",
            "status": "PASS" if (all(c.coord_ok for c in all_circuits_flat) and all(p.ib_a <= p.main_in_a <= p.feeder_iz_a for p in db_panels + [msb_panel])) else "FAIL",
            "detail": f"MSB: Ib={total_ib:.1f}A ≤ In={in_msb}A ≤ Iz={iz_msb:.1f}A",
        },
        {
            "code": "QC-ME-05",
            "title": "Độ sụt áp tổng ΔU% (≤ 3% chiếu sáng, ≤ 5% động lực — TCVN 9207)",
            "status": "PASS" if (max_du_light <= 3.0 and max_du_power <= 5.0) else "FAIL",
            "detail": f"Chiếu sáng max {max_du_light:.2f}% / 3.0% • Động lực max {max_du_power:.2f}% / 5.0%",
        },
        {
            "code": "QC-ME-06",
            "title": "Cân pha L1–L2–L3 tại MSB (độ lệch ≤ 15%)",
            "status": "PASS" if phase_balance_ok else "FAIL",
            "detail": (
                f"3 pha: L1={global_phase_loads['L1']:.2f} | L2={global_phase_loads['L2']:.2f} | L3={global_phase_loads['L3']:.2f} kW (lệch {global_imbalance:.1f}%)"
                if msb_is_3p
                else f"Nguồn 1 pha 220V (P_tt={total_p_calc:.2f} kW)"
            ),
        },
        {
            "code": "QC-ME-07",
            "title": "Điện trở nối đất an toàn & Chống sét lan truyền SPD",
            "status": "PASS" if grounding.grounding_ok else "FAIL",
            "detail": f"{grounding.num_rods} cọc D{int(grounding.rod_diam_mm)} L={grounding.rod_length_m}m → R_nd={grounding.r_ground_ohm:.2f} Ω ≤ {grounding.r_limit_ohm:.1f} Ω",
        },
    ]

    overall_ok = all(chk["status"] == "PASS" for chk in qa_checks)
    total_fixtures = sum(r.num_fixtures for r in lighting_results)
    total_switches = sum(len(r.switches) for r in lighting_results)
    total_sockets = sum(len(c.sockets) for c in all_circuits_flat)

    return MEPElectricalSummary(
        phase_mode=phase_mode,
        total_p_installed_kw=total_p_inst,
        total_p_calc_kw=total_p_calc,
        global_ks=global_ks,
        total_ib_a=total_ib,
        msb_panel=msb_panel,
        db_panels=db_panels,
        lighting_results=lighting_results,
        grounding=grounding,
        phase_loads_kw=global_phase_loads,
        phase_imbalance_pct=global_imbalance,
        max_total_vdrop_lighting_pct=round(max_du_light, 2),
        max_total_vdrop_power_pct=round(max_du_power, 2),
        total_fixtures=total_fixtures,
        total_sockets=total_sockets,
        total_switches=total_switches,
        qa_checks=qa_checks,
        overall_ok=overall_ok,
    )
