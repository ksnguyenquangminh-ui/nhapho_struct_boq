"""Quản lý tọa độ bố trí thiết bị MEP 3D (x, y, z, wall_side) & đo chiều dài tuyến ống 3D.

Thuần Python (0 import streamlit). Phục vụ bộ biên tập 2D CAD (Mặt bằng & Mặt cắt tường),
đo chiều dài dây dẫn thực tế (Đợt 84), sơ đồ đấu dây tủ điện (Đợt 85) và mô hình 3D WebGL (Đợt 86).
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional, Tuple

from core.mep.mep_models import MEPProjectInput, MEPRoomSpec
from core.mep.mep_plumbing_models import MEPFullDesignResult

SYMBOL_DEFAULTS: Dict[str, Dict[str, Any]] = {
    "light_led": {"label": "Đèn LED âm trần", "mount": "ceiling", "z_m": 2.90, "category": "lighting", "wire_mm2": 1.5, "cores": 2},
    "light_tube": {"label": "Đèn LED tuýp 18W", "mount": "ceiling", "z_m": 2.90, "category": "lighting", "wire_mm2": 1.5, "cores": 2},
    "sw_1way": {"label": "Công tắc 1 chiều (S1)", "mount": "wall", "z_m": 1.20, "category": "lighting", "wire_mm2": 1.5, "cores": 2},
    "sw_2way": {"label": "Công tắc đảo chiều (S2c)", "mount": "wall", "z_m": 1.20, "category": "lighting", "wire_mm2": 1.5, "cores": 3},
    "sw_3way": {"label": "Công tắc trung gian (Stg)", "mount": "wall", "z_m": 1.20, "category": "lighting", "wire_mm2": 1.5, "cores": 4},
    "socket_double": {"label": "Ổ cắm đôi 2P+E", "mount": "wall", "z_m": 0.40, "category": "socket_general", "wire_mm2": 2.5, "cores": 3},
    "socket_wet": {"label": "Ổ cắm IP44 (RCBO)", "mount": "wall", "z_m": 1.15, "category": "socket_wet", "wire_mm2": 2.5, "cores": 3},
    "ac_unit": {"label": "Điều hòa 20A (AC)", "mount": "wall", "z_m": 2.20, "category": "ac", "wire_mm2": 2.5, "cores": 3},
    "cooker": {"label": "Bếp từ 4kW (RCBO)", "mount": "wall", "z_m": 0.80, "category": "kitchen_cooker", "wire_mm2": 4.0, "cores": 3},
    "water_heater": {"label": "Bình nóng lạnh 2.5kW", "mount": "wall", "z_m": 2.10, "category": "water_heater", "wire_mm2": 2.5, "cores": 3},
    "washing_machine": {"label": "Máy giặt (RCBO)", "mount": "wall", "z_m": 1.10, "category": "laundry", "wire_mm2": 2.5, "cores": 3},
    "db_panel": {"label": "Tủ điện tầng DB", "mount": "wall", "z_m": 1.50, "category": "panel", "wire_mm2": 6.0, "cores": 3},
}


def detect_wall_side(room: MEPRoomSpec, x_m: float, y_m: float) -> Tuple[str, int]:
    """Xác định bức tường gần nhất (north/south/west/east) và góc xoay ký hiệu TCVN."""
    d_west = abs(x_m - room.x0_m)
    d_east = abs(room.x1_m - x_m)
    d_south = abs(y_m - room.y0_m)
    d_north = abs(room.y1_m - y_m)
    best = min((d_south, "south", 0), (d_east, "east", 90), (d_north, "north", 180), (d_west, "west", 270), key=lambda t: t[0])
    return best[1], best[2]


def find_room_for_point(rooms: List[MEPRoomSpec], x_m: float, y_m: float) -> Optional[MEPRoomSpec]:
    """Tìm phòng chứa điểm (x, y); nếu nằm ngoài biên nhẹ thì chọn phòng có tâm gần nhất."""
    for r in rooms:
        if r.x0_m - 0.05 <= x_m <= r.x1_m + 0.05 and r.y0_m - 0.05 <= y_m <= r.y1_m + 0.05:
            return r
    if not rooms:
        return None
    return min(rooms, key=lambda r: (0.5 * (r.x0_m + r.x1_m) - x_m) ** 2 + (0.5 * (r.y0_m + r.y1_m) - y_m) ** 2)


def build_story_cad_placements_from_elec(
    mep_in: MEPProjectInput,
    elec: Any,
    story_index: int,
) -> List[Dict[str, Any]]:
    """Tổng hợp danh sách đối tượng đặt trên bản vẽ CAD 2D/Mặt cắt cho 1 tầng.

    Nếu người dùng đã lưu `custom_placements` trên các phòng của tầng này, ưu tiên trả về chính xác
    tọa độ đã chỉnh sửa; nếu chưa, tự khởi tạo sạch từ kết quả tính toán Điện.
    """
    s_rooms = [r for r in mep_in.rooms if r.story_index == story_index]
    room_map = {r.room_id: r for r in s_rooms}

    saved: List[Dict[str, Any]] = []
    for r in s_rooms:
        for item in (getattr(r, "custom_placements", None) or []):
            if isinstance(item, dict) and "symbol" in item:
                saved.append(copy.deepcopy(item))

    db_node = next((n for n in mep_in.riser_nodes if n.node_type == "DB" and n.story_index == story_index), None)
    db_x = round(db_node.x_m, 3) if db_node else 0.12
    db_y = round(db_node.y_m, 3) if db_node else round(mep_in.length_m * 0.50, 3)
    db_lbl = db_node.label if db_node else f"DB-T{story_index + 1}"

    if saved:
        if not any(p.get("symbol") == "db_panel" for p in saved):
            rm_db = find_room_for_point(s_rooms, db_x, db_y)
            w_side, rot = detect_wall_side(rm_db, db_x, db_y) if rm_db else ("west", 270)
            saved.insert(
                0,
                {
                    "id": f"DB-{story_index}",
                    "symbol": "db_panel",
                    "label": db_lbl,
                    "room_id": rm_db.room_id if rm_db else "",
                    "x_m": db_x,
                    "y_m": db_y,
                    "z_m": 1.50,
                    "wall_side": w_side,
                    "rotation_deg": rot,
                    "circuit_id": db_lbl,
                },
            )
        return saved

    items: List[Dict[str, Any]] = []
    # 1. Tủ điện tầng DB
    rm_db = find_room_for_point(s_rooms, db_x, db_y)
    w_side_db, rot_db = detect_wall_side(rm_db, db_x, db_y) if rm_db else ("west", 270)
    items.append(
        {
            "id": f"DB-{story_index}",
            "symbol": "db_panel",
            "label": db_lbl,
            "room_id": rm_db.room_id if rm_db else "",
            "x_m": db_x,
            "y_m": db_y,
            "z_m": 1.50,
            "wall_side": w_side_db,
            "rotation_deg": rot_db,
            "circuit_id": db_lbl,
        }
    )

    # 2. Đèn & Công tắc từ kết quả chiếu sáng
    for rl in elec.lighting_results:
        if rl.story_index != story_index:
            continue
        rm = room_map.get(rl.room_id)
        ceil_z = round(rm.ceiling_h_m, 2) if rm else 2.90
        sym_l = "light_tube" if ("tuýp" in rl.luminaire_name.lower() or "panel" in rl.luminaire_name.lower()) else "light_led"
        for fx in rl.fixtures:
            items.append(
                {
                    "id": fx.fixture_id,
                    "symbol": sym_l,
                    "label": f"{fx.fixture_id} ({int(fx.power_w)}W)",
                    "room_id": rl.room_id,
                    "x_m": round(float(fx.x_m), 3),
                    "y_m": round(float(fx.y_m), 3),
                    "z_m": ceil_z,
                    "wall_side": "ceiling",
                    "rotation_deg": 0,
                    "circuit_id": fx.circuit_id,
                }
            )
        for sw in rl.switches:
            sym_sw = "sw_2way" if sw.switch_type == "dao_chieu" else "sw_1way"
            ws, rot = detect_wall_side(rm, sw.x_m, sw.y_m) if rm else ("west", 270)
            items.append(
                {
                    "id": sw.switch_id,
                    "symbol": sym_sw,
                    "label": sw.switch_id,
                    "room_id": rl.room_id,
                    "x_m": round(float(sw.x_m), 3),
                    "y_m": round(float(sw.y_m), 3),
                    "z_m": round(float(sw.mount_h_m), 2),
                    "wall_side": ws,
                    "rotation_deg": rot,
                    "circuit_id": sw.controls_circuit_id,
                }
            )

    # 3. Ổ cắm, ĐHKK, Bếp từ, Bình nóng lạnh, Máy giặt
    sk_sym_map = {
        "doi_thuong": "socket_double",
        "chong_am": "socket_wet",
        "ac_20A": "ac_unit",
        "bep_tu": "cooker",
        "binh_nong_lanh": "water_heater",
        "may_giat": "washing_machine",
    }
    pnl = next((p for p in elec.db_panels if p.story_index == story_index), None)
    if pnl is not None:
        for c in pnl.circuits:
            for sk in c.sockets:
                rm = room_map.get(sk.room_id)
                sym_k = sk_sym_map.get(sk.socket_type, "socket_double")
                ws, rot = detect_wall_side(rm, sk.x_m, sk.y_m) if rm else ("east", 90)
                items.append(
                    {
                        "id": sk.socket_id,
                        "symbol": sym_k,
                        "label": sk.socket_id,
                        "room_id": sk.room_id,
                        "x_m": round(float(sk.x_m), 3),
                        "y_m": round(float(sk.y_m), 3),
                        "z_m": round(float(sk.mount_h_m), 2),
                        "wall_side": ws,
                        "rotation_deg": rot,
                        "circuit_id": c.circuit_id,
                    }
                )
    return items


def build_story_cad_placements(
    mep_in: MEPProjectInput,
    full_res: MEPFullDesignResult,
    story_index: int,
) -> List[Dict[str, Any]]:
    """Wrapper tương thích nhận MEPFullDesignResult."""
    return build_story_cad_placements_from_elec(mep_in, full_res.electrical, story_index)


def apply_story_cad_placements(
    mep_in: MEPProjectInput,
    story_index: int,
    placements: List[Dict[str, Any]],
) -> int:
    """Lưu danh sách tọa độ thiết bị từ trình biên tập 2D CAD về từng phòng & đồng bộ vị trí Tủ DB."""
    s_rooms = [r for r in mep_in.rooms if r.story_index == story_index]
    if not s_rooms:
        return 0
    for r in s_rooms:
        r.custom_placements = []

    saved_count = 0
    for raw in placements:
        if not isinstance(raw, dict):
            continue
        sym = str(raw.get("symbol", "") or "")
        if sym not in SYMBOL_DEFAULTS:
            continue
        x_m = round(max(0.0, min(mep_in.width_m, float(raw.get("x_m", 0.0) or 0.0))), 3)
        y_m = round(max(0.0, min(mep_in.length_m, float(raw.get("y_m", 0.0) or 0.0))), 3)
        rm = find_room_for_point(s_rooms, x_m, y_m)
        if rm is None:
            continue
        max_z = max(2.2, float(rm.ceiling_h_m))
        def_spec = SYMBOL_DEFAULTS[sym]
        z_raw = float(raw.get("z_m", def_spec["z_m"]) or def_spec["z_m"])
        z_m = round(max(0.15, min(max_z, z_raw)), 2)

        if def_spec["mount"] == "ceiling":
            ws, rot = "ceiling", int(raw.get("rotation_deg", 0) or 0)
            z_m = round(max_z, 2)
        else:
            ws = str(raw.get("wall_side") or "")
            if ws not in ("north", "south", "east", "west"):
                ws, rot = detect_wall_side(rm, x_m, y_m)
            else:
                rot = int(raw.get("rotation_deg", {"south": 0, "east": 90, "north": 180, "west": 270}[ws]) or 0)

        rec = {
            "id": str(raw.get("id") or f"DEV-{story_index}-{saved_count + 1}"),
            "symbol": sym,
            "label": str(raw.get("label") or def_spec["label"]),
            "room_id": rm.room_id,
            "x_m": x_m,
            "y_m": y_m,
            "z_m": z_m,
            "wall_side": ws,
            "rotation_deg": rot,
            "circuit_id": str(raw.get("circuit_id") or ""),
        }
        rm.custom_placements.append(rec)
        saved_count += 1

        if sym == "db_panel":
            for nd in mep_in.riser_nodes:
                if nd.node_type == "DB" and nd.story_index == story_index:
                    nd.x_m = x_m
                    nd.y_m = y_m
    return saved_count


def calc_3d_wire_lengths_from_placements(
    mep_in: MEPProjectInput,
    story_index: int,
    placements: List[Dict[str, Any]],
    socket_routing_mode: Optional[str] = None,
) -> Dict[str, Any]:
    """Đo bóc chiều dài ống PVC & tổng mét dây đồng 3D vuông góc (Manhattan + trục đứng Z) từ Tủ DB."""
    from core.mep.mep_circuit_routing import resolve_route_plane

    mode = str(socket_routing_mode or getattr(mep_in, "socket_routing_mode", "ceiling") or "ceiling").lower()
    db_item = next((p for p in placements if p.get("symbol") == "db_panel"), None)
    db_x = float(db_item["x_m"]) if db_item else 0.15
    db_y = float(db_item["y_m"]) if db_item else mep_in.length_m * 0.5
    db_z = float(db_item["z_m"]) if db_item else 1.50

    s_rooms = [r for r in mep_in.rooms if r.story_index == story_index]
    z_ceil = max((float(r.ceiling_h_m) for r in s_rooms), default=2.90)
    z_floor = 0.06

    conduit_by_cat: Dict[str, float] = {}
    wire_by_mm2: Dict[str, float] = {"1.5": 0.0, "2.5": 0.0, "4.0": 0.0, "6.0": 0.0}
    total_conduit_m = 0.0
    total_wire_m = 0.0

    for p in placements:
        sym = str(p.get("symbol", "") or "")
        if sym == "db_panel" or sym not in SYMBOL_DEFAULTS:
            continue
        sp = SYMBOL_DEFAULTS[sym]
        px, py, pz = float(p.get("x_m", 0.0)), float(p.get("y_m", 0.0)), float(p.get("z_m", sp["z_m"]))
        r_plane = resolve_route_plane(str(sp["category"]), mode, pz)
        z_ref = z_ceil if r_plane == "ceiling" else z_floor
        # Đường ống đi từ Tủ DB lên trần (hoặc xuống sàn) -> chạy vuông góc X, Y -> thả/lên đứng tới thiết bị + 0.6m dư đấu nối
        l_pipe = abs(z_ref - db_z) + abs(px - db_x) + abs(py - db_y) + abs(z_ref - pz) + 0.60
        if sp["category"] == "lighting":
            # Chiếu sáng đi nối tiếp giữa các đèn -> hệ số rút gọn 0.55 so với đi tia độc lập từ DB
            l_pipe = max(2.2, l_pipe * 0.55)
        elif sp["category"] in ("socket_general", "socket_wet"):
            # Ổ cắm đi vòng nối tiếp dọc tường -> hệ số 0.68
            l_pipe = max(2.5, l_pipe * 0.68)
        l_pipe = round(l_pipe, 2)
        cat = str(sp["category"])
        conduit_by_cat[cat] = round(conduit_by_cat.get(cat, 0.0) + l_pipe, 2)
        w_len = round(l_pipe * int(sp["cores"]), 2)
        mm2_k = f"{float(sp['wire_mm2']):g}"
        wire_by_mm2[mm2_k] = round(wire_by_mm2.get(mm2_k, 0.0) + w_len, 2)
        total_conduit_m += l_pipe
        total_wire_m += w_len

    return {
        "story_index": story_index,
        "device_count": sum(1 for p in placements if p.get("symbol") != "db_panel"),
        "total_conduit_m": round(total_conduit_m, 1),
        "total_wire_m": round(total_wire_m, 1),
        "conduit_by_cat": conduit_by_cat,
        "wire_by_mm2": wire_by_mm2,
    }
