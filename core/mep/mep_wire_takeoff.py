"""Bóc tách Dây điện theo tọa độ 3D thực đo (tiết diện + màu dây TCVN) & Bảng đầu cốt Tủ điện.

Thuần Python (0 import streamlit).
- Đọc trực tiếp tọa độ 3D (x, y, z, wall_side) từ trình biên tập CAD 2D của từng tầng.
- Tính chiều dài ống PVC (D20/D25/D32) và số mét dây đồng theo từng tiết diện & màu dây chuẩn VN:
  + Pha L1 (Đỏ), Pha L2 (Vàng), Pha L3 (Xanh dương đậm / Đen)
  + Dây khiển / đảo chiều cầu thang (Cam / Tím)
  + Trung tính N (Xanh dương nhạt)
  + Tiếp địa an toàn PE (Vàng-Xanh)
- Sinh bảng Đánh số đầu cốt (Wire Ferrule Schedule) cho Tủ tổng MSB và từng Tủ tầng DB.
"""

from __future__ import annotations

from typing import Any, Dict, List

from core.mep.mep_cad_placements import SYMBOL_DEFAULTS, build_story_cad_placements_from_elec
from core.mep.mep_models import MEPElectricalSummary, MEPProjectInput, PanelBoardResult
from core.mep.mep_plumbing_models import MEPFullDesignResult


def _add_wire(bucket: Dict[str, Dict[str, Any]], key: str, spec_label: str, color_vn: str, mm2: float, meters: float) -> None:
    if meters <= 0.0:
        return
    if key not in bucket:
        bucket[key] = {
            "code": key,
            "wire_spec": spec_label,
            "color_vn": color_vn,
            "mm2": mm2,
            "length_m": 0.0,
        }
    bucket[key]["length_m"] = round(bucket[key]["length_m"] + meters, 1)


def compute_3d_wire_takeoff_from_input(
    mep_in: MEPProjectInput,
    elec: MEPElectricalSummary,
) -> Dict[str, Any]:
    """Tổng hợp bóc tách dây đồng, ống luồn PVC & đế âm toàn công trình dựa trên tọa độ bố trí 3D."""

    wire_rows_map: Dict[str, Dict[str, Any]] = {}
    conduit_m: Dict[int, float] = {20: 0.0, 25: 0.0, 32: 0.0, 40: 0.0}
    per_story_rows: List[Dict[str, Any]] = []
    total_flush_boxes = 0
    total_junction_boxes = 0

    story_indices = sorted({r.story_index for r in mep_in.rooms}) or [0]
    pnl_by_story = {p.story_index: p for p in elec.db_panels}

    # 1. Cáp trục chính từ Công tơ EVN -> MSB và từ MSB -> từng Tủ tầng DB
    msb = elec.msb_panel
    s_msb = float(msb.feeder_phase_mm2)
    pe_msb = float(msb.feeder_pe_mm2)
    l_msb = float(msb.feeder_length_m) * 1.10  # +10% uốn tủ & đầu cốt
    if msb.phase_mode == "3P":
        _add_wire(wire_rows_map, f"CU-{s_msb:g}-L1", f"Cu/PVC {s_msb:g} mm²", "Đỏ (Pha L1)", s_msb, l_msb)
        _add_wire(wire_rows_map, f"CU-{s_msb:g}-L2", f"Cu/PVC {s_msb:g} mm²", "Vàng (Pha L2)", s_msb, l_msb)
        _add_wire(wire_rows_map, f"CU-{s_msb:g}-L3", f"Cu/PVC {s_msb:g} mm²", "Đen/Xanh đậm (Pha L3)", s_msb, l_msb)
    else:
        _add_wire(wire_rows_map, f"CU-{s_msb:g}-L1", f"Cu/PVC {s_msb:g} mm²", "Đỏ (Pha L)", s_msb, l_msb)
    _add_wire(wire_rows_map, f"CU-{s_msb:g}-N", f"Cu/PVC {s_msb:g} mm²", "Xanh dương (Trung tính N)", s_msb, l_msb)
    _add_wire(wire_rows_map, f"CU-{pe_msb:g}-PE", f"Cu/PVC {pe_msb:g} mm²", "Vàng-Xanh (Tiếp địa PE)", pe_msb, l_msb)
    c_msb = int(msb.feeder_conduit_mm)
    conduit_m[c_msb] = round(conduit_m.get(c_msb, 0.0) + l_msb, 1)

    for pnl in elec.db_panels:
        s_f = float(pnl.feeder_phase_mm2)
        pe_f = float(pnl.feeder_pe_mm2)
        l_f = float(pnl.feeder_length_m) * 1.08
        if pnl.phase_mode == "3P":
            _add_wire(wire_rows_map, f"CU-{s_f:g}-L1", f"Cu/PVC {s_f:g} mm²", "Đỏ (Pha L1)", s_f, l_f)
            _add_wire(wire_rows_map, f"CU-{s_f:g}-L2", f"Cu/PVC {s_f:g} mm²", "Vàng (Pha L2)", s_f, l_f)
            _add_wire(wire_rows_map, f"CU-{s_f:g}-L3", f"Cu/PVC {s_f:g} mm²", "Đen/Xanh đậm (Pha L3)", s_f, l_f)
        else:
            _add_wire(wire_rows_map, f"CU-{s_f:g}-L1", f"Cu/PVC {s_f:g} mm²", "Đỏ (Pha L)", s_f, l_f)
        _add_wire(wire_rows_map, f"CU-{s_f:g}-N", f"Cu/PVC {s_f:g} mm²", "Xanh dương (Trung tính N)", s_f, l_f)
        _add_wire(wire_rows_map, f"CU-{pe_f:g}-PE", f"Cu/PVC {pe_f:g} mm²", "Vàng-Xanh (Tiếp địa PE)", pe_f, l_f)
        cf = int(pnl.feeder_conduit_mm)
        conduit_m[cf] = round(conduit_m.get(cf, 0.0) + l_f, 1)

    # 2. Mạng dây nhánh từng tầng dựa trên tọa độ 3D thực tế (x, y, z)
    for s_idx in story_indices:
        s_rooms = [r for r in mep_in.rooms if r.story_index == s_idx]
        s_name = s_rooms[0].story_name if s_rooms else f"Tầng {s_idx + 1}"
        placements = build_story_cad_placements_from_elec(mep_in, elec, s_idx)
        db_item = next((p for p in placements if p.get("symbol") == "db_panel"), None)
        db_x = float(db_item["x_m"]) if db_item else 0.15
        db_y = float(db_item["y_m"]) if db_item else mep_in.length_m * 0.5
        db_z = float(db_item["z_m"]) if db_item else 1.50
        z_ceil = max((float(r.ceiling_h_m) for r in s_rooms), default=2.90)

        pnl = pnl_by_story.get(s_idx)
        dominant_phase = "L1"
        if pnl is not None and pnl.circuits:
            dominant_phase = pnl.circuits[0].phase if pnl.circuits[0].phase in ("L1", "L2", "L3") else "L1"
        ph_color_map = {"L1": "Đỏ (Pha L1)", "L2": "Vàng (Pha L2)", "L3": "Đen/Xanh đậm (Pha L3)"}

        st_pipe = 0.0
        st_wire_15 = 0.0
        st_wire_25 = 0.0
        st_wire_40 = 0.0
        st_devs = 0

        for p in placements:
            sym = str(p.get("symbol", "") or "")
            if sym == "db_panel" or sym not in SYMBOL_DEFAULTS:
                continue
            sp = SYMBOL_DEFAULTS[sym]
            st_devs += 1
            px, py, pz = float(p.get("x_m", 0.0)), float(p.get("y_m", 0.0)), float(p.get("z_m", sp["z_m"]))
            from core.mep.mep_circuit_routing import resolve_route_plane
            _r_plane = resolve_route_plane(str(sp["category"]), str(getattr(mep_in, "socket_routing_mode", "ceiling") or "ceiling"), pz)
            _z_ref = z_ceil if _r_plane == "ceiling" else 0.06
            l_base = abs(_z_ref - db_z) + abs(px - db_x) + abs(py - db_y) + abs(_z_ref - pz) + 0.65

            if sp["mount"] == "wall":
                total_flush_boxes += 1
            else:
                total_junction_boxes += 1

            if sym in ("light_led", "light_tube"):
                l_pipe = max(2.2, l_base * 0.52)
                st_pipe += l_pipe
                conduit_m[20] = round(conduit_m[20] + l_pipe, 1)
                _add_wire(wire_rows_map, "CU-1.5-CTRL", "Cu/PVC 1.5 mm²", "Vàng/Trắng (Khiển đèn)", 1.5, l_pipe)
                _add_wire(wire_rows_map, "CU-1.5-N", "Cu/PVC 1.5 mm²", "Xanh dương (Trung tính N)", 1.5, l_pipe)
                _add_wire(wire_rows_map, "CU-1.5-PE", "Cu/PVC 1.5 mm²", "Vàng-Xanh (Tiếp địa PE)", 1.5, l_pipe * 0.5)
                st_wire_15 += l_pipe * 2.5
            elif sym in ("sw_1way", "sw_2way", "sw_3way"):
                l_pipe = max(2.4, abs(z_ceil - pz) + 1.8)
                st_pipe += l_pipe
                conduit_m[20] = round(conduit_m[20] + l_pipe, 1)
                _add_wire(wire_rows_map, f"CU-1.5-{dominant_phase}", "Cu/PVC 1.5 mm²", ph_color_map[dominant_phase], 1.5, l_pipe)
                _add_wire(wire_rows_map, "CU-1.5-CTRL", "Cu/PVC 1.5 mm²", "Vàng/Trắng (Khiển đèn)", 1.5, l_pipe)
                st_wire_15 += l_pipe * 2.0
                if sym in ("sw_2way", "sw_3way"):
                    # 2 sợi dây đảo chiều T1 (Cam) & T2 (Tím) chạy nối giữa các tầng cầu thang
                    l_trav = round(max(4.5, z_ceil + 2.2), 1)
                    conduit_m[20] = round(conduit_m[20] + l_trav * 0.5, 1)
                    _add_wire(wire_rows_map, "CU-1.5-T12", "Cu/PVC 1.5 mm²", "Cam/Tím (Đảo chiều T1-T2)", 1.5, l_trav * 2.0)
                    st_wire_15 += l_trav * 2.0
            elif sym == "cooker":
                l_pipe = round(l_base * 1.05, 1)
                st_pipe += l_pipe
                conduit_m[25] = round(conduit_m[25] + l_pipe, 1)
                _add_wire(wire_rows_map, f"CU-4-{dominant_phase}", "Cu/PVC 4.0 mm²", ph_color_map[dominant_phase], 4.0, l_pipe)
                _add_wire(wire_rows_map, "CU-4-N", "Cu/PVC 4.0 mm²", "Xanh dương (Trung tính N)", 4.0, l_pipe)
                _add_wire(wire_rows_map, "CU-4-PE", "Cu/PVC 4.0 mm²", "Vàng-Xanh (Tiếp địa PE)", 4.0, l_pipe)
                st_wire_40 += l_pipe * 3.0
            else:
                # Ổ cắm đôi, Ổ IP44, ĐHKK, Bình nóng lạnh, Máy giặt -> 2.5 mm² (3 sợi L + N + PE)
                factor = 0.68 if sym in ("socket_double", "socket_wet") else 1.0
                l_pipe = round(max(2.6, l_base * factor), 1)
                st_pipe += l_pipe
                conduit_m[20] = round(conduit_m[20] + l_pipe, 1)
                _add_wire(wire_rows_map, f"CU-2.5-{dominant_phase}", "Cu/PVC 2.5 mm²", ph_color_map[dominant_phase], 2.5, l_pipe)
                _add_wire(wire_rows_map, "CU-2.5-N", "Cu/PVC 2.5 mm²", "Xanh dương (Trung tính N)", 2.5, l_pipe)
                _add_wire(wire_rows_map, "CU-2.5-PE", "Cu/PVC 2.5 mm²", "Vàng-Xanh (Tiếp địa PE)", 2.5, l_pipe)
                st_wire_25 += l_pipe * 3.0

        per_story_rows.append(
            {
                "Tầng": s_name,
                "Tủ phân phối": pnl.panel_id if pnl else f"DB-T{s_idx + 1}",
                "Số điểm đặt": st_devs,
                "Ống PVC (m)": round(st_pipe, 1),
                "Dây 1.5 mm² (m)": round(st_wire_15, 1),
                "Dây 2.5 mm² (m)": round(st_wire_25, 1),
                "Dây 4.0 mm² (m)": round(st_wire_40, 1),
            }
        )

    wire_schedule = sorted(wire_rows_map.values(), key=lambda x: (x["mm2"], x["code"]))
    total_wire_m = round(sum(r["length_m"] for r in wire_schedule), 1)
    total_conduit_m = round(sum(conduit_m.values()), 1)

    return {
        "wire_schedule": wire_schedule,
        "per_story": per_story_rows,
        "conduit_m": {k: round(v, 1) for k, v in sorted(conduit_m.items()) if v > 0.0},
        "total_wire_m": total_wire_m,
        "total_conduit_m": total_conduit_m,
        "total_flush_boxes": total_flush_boxes,
        "total_junction_boxes": max(1, total_junction_boxes // 2),
    }


def compute_building_3d_wire_takeoff(full_res: MEPFullDesignResult) -> Dict[str, Any]:
    """Wrapper tương thích nhận MEPFullDesignResult."""
    return compute_3d_wire_takeoff_from_input(full_res.mep_input, full_res.electrical)


def build_panel_ferrule_schedule(panel: PanelBoardResult) -> List[Dict[str, Any]]:
    """Sinh bảng Đánh số đầu cốt dây (Wire Ferrule Schedule) chuẩn thi công đấu tủ MSB/DB."""
    rows: List[Dict[str, Any]] = []
    # Lộ nguồn vào
    rows.append(
        {
            "STT": 0,
            "Mã đầu cốt": f"{panel.panel_id}-IN",
            "Khí cụ trên thanh DIN": f"{panel.main_breaker_type} Tổng {panel.main_poles} {panel.main_in_a}A",
            "Cực pha đấu nối": "L1–L2–L3" if panel.phase_mode == "3P" else "L (220V)",
            "Quy tắc đấu Nguội (N)": "Đấu cực N-out vào Thanh cái N-Bar tổng",
            "Quy cách cáp": panel.feeder_cable_spec,
            "Ghi chú thi công": "Bấm đầu cốt pin / khuyên đồng, siết lực chuẩn",
        }
    )
    for idx, c in enumerate(panel.circuits, start=1):
        is_rcbo = (c.rcd_ma == 30)
        rows.append(
            {
                "STT": idx,
                "Mã đầu cốt": c.circuit_id,
                "Khí cụ trên thanh DIN": f"{c.breaker_type} {c.poles} {c.in_a}A" + (" (30mA)" if is_rcbo else ""),
                "Cực pha đấu nối": c.phase,
                "Quy tắc đấu Nguội (N)": (
                    "BẮT BUỘC đấu riêng cực N-out của RCBO (KHÔNG chập N-Bar)"
                    if is_rcbo
                    else "Đấu chung vào Thanh trung tính N-Bar"
                ),
                "Quy cách cáp": c.cable_spec,
                "Ghi chú thi công": c.description,
            }
        )
    return rows
