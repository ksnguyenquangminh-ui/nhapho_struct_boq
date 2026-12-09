"""Lõi định tuyến ống luồn & dây điện 3D chính xác xuất phát từ từng CB trên Tủ điện tầng DB.

Thuần Python (0 import streamlit).
- Tách riêng hệ thống Chiếu sáng (luôn đi lên trần: CB -> Công tắc -> chuỗi Đèn) và hệ thống Ổ cắm
  (tùy chọn `ceiling` đi lên trần hoặc `floor` đi âm sàn).
- Các lộ động lực riêng (CB Máy lạnh từng phòng, CB Bếp từ, CB Bình nóng lạnh, CB Máy giặt,
  CB Thiết bị tùy chỉnh) tẻ thành các đường ống nhánh độc lập từ đúng CB tương ứng trên tủ DB.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from core.mep.mep_models import MEPProjectInput

_CATEGORY_STYLE: Dict[str, Dict[str, Any]] = {
    "lighting": {"group": "lighting", "color": "#facc15", "label": "Chiếu sáng", "radius_m": 0.012},
    "socket_general": {"group": "socket", "color": "#38bdf8", "label": "Ổ cắm thường", "radius_m": 0.013},
    "socket_wet": {"group": "socket", "color": "#f87171", "label": "Ổ cắm ẩm RCBO", "radius_m": 0.013},
    "ac": {"group": "ac", "color": "#a78bfa", "label": "Điều hòa (AC)", "radius_m": 0.014},
    "kitchen_cooker": {"group": "dedicated", "color": "#fb923c", "label": "Bếp từ", "radius_m": 0.016},
    "water_heater": {"group": "dedicated", "color": "#fb7185", "label": "Bình nóng lạnh", "radius_m": 0.014},
    "laundry": {"group": "dedicated", "color": "#06b6d4", "label": "Máy giặt", "radius_m": 0.014},
    "ev_charger": {"group": "dedicated", "color": "#10b981", "label": "Sạc xe EV", "radius_m": 0.018},
    "custom_dedicated": {"group": "dedicated", "color": "#34d399", "label": "Thiết bị riêng", "radius_m": 0.014},
}

_SYM_TO_CAT: Dict[str, str] = {
    "light_led": "lighting",
    "light_tube": "lighting",
    "sw_1way": "lighting",
    "sw_2way": "lighting",
    "sw_3way": "lighting",
    "socket_double": "socket_general",
    "socket_wet": "socket_wet",
    "ac_unit": "ac",
    "cooker": "kitchen_cooker",
    "water_heater": "water_heater",
    "washing_machine": "laundry",
}


def resolve_route_plane(category: str, socket_routing_mode: str, z_m: float = 1.0) -> str:
    """Xác định mặt phẳng đi ống chuẩn thi công: 'ceiling' (lên trần) hoặc 'floor' (xuống sàn).

    Quy tắc kỹ thuật:
    - Chiếu sáng (đèn + công tắc): LUÔN đi lên trần ('ceiling').
    - Điều hòa (+2.20m) và Bình nóng lạnh (+2.10m): LUÔN đi lên trần ('ceiling').
    - Hệ Ổ cắm (thường & IP44) và tải đặt thấp (Bếp từ, Máy giặt, EV, Tải riêng thấp):
      theo lựa chọn của kỹ sư ('ceiling' hoặc 'floor').
    """
    mode = "floor" if str(socket_routing_mode or "ceiling").lower() == "floor" else "ceiling"
    if category in ("lighting", "ac", "water_heater"):
        return "ceiling"
    if category in ("socket_general", "socket_wet", "kitchen_cooker", "laundry"):
        return mode
    if category in ("ev_charger", "custom_dedicated"):
        return mode if float(z_m or 0.0) < 1.80 else "ceiling"
    return mode


def _polyline_length(pts: List[List[float]]) -> float:
    total = 0.0
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        total += math.sqrt((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 + (b[2] - a[2]) ** 2)
    return round(total, 2)


def _dedup_pts(pts: List[List[float]]) -> List[List[float]]:
    out: List[List[float]] = []
    for pt in pts:
        p_r = [round(float(pt[0]), 3), round(float(pt[1]), 3), round(float(pt[2]), 3)]
        if not out:
            out.append(p_r)
        else:
            prev = out[-1]
            if abs(p_r[0] - prev[0]) + abs(p_r[1] - prev[1]) + abs(p_r[2] - prev[2]) > 1e-3:
                out.append(p_r)
    return out


def _infer_cb_for_device(
    p: Dict[str, Any],
    cb_list: List[Dict[str, Any]],
    cb_by_id: Dict[str, Dict[str, Any]],
    room_map: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    cid_raw = str(p.get("circuit_id") or "").strip()
    if cid_raw and cid_raw in cb_by_id:
        return cb_by_id[cid_raw]

    sym = str(p.get("symbol") or "")
    cat = _SYM_TO_CAT.get(sym, "socket_general")
    rid = str(p.get("room_id") or "")
    rm = room_map.get(rid)
    rm_label = str(getattr(rm, "label", "") or "").lower() if rm is not None else ""
    is_wet = bool(getattr(rm, "is_wet_zone", False)) if rm is not None else False

    # 1. Ưu tiên khớp chính xác theo (category + room_id hoặc tên phòng) — đặc biệt cho CB Máy lạnh / Bếp / Nóng lạnh từng phòng
    candidates = [c for c in cb_list if c["category"] == cat]
    if rid:
        for c in candidates:
            if rid in c["room_ids"]:
                return c
        if rm_label:
            for c in candidates:
                if rm_label in c["description"].lower():
                    return c

    # 2. Chiếu sáng ưu tiên khớp CB khô (CS) vs CB ẩm (CSW)
    if cat == "lighting" and candidates:
        for c in candidates:
            if bool(c["rcd_ma"] == 30) == is_wet:
                return c
        return candidates[0]

    # 3. Ổ cắm hoặc tải chuyên biệt có sẵn CB cùng nhóm
    if candidates:
        return candidates[0]

    # 4. Fallback nếu chưa có CB cùng loại (ví dụ kỹ sư vừa thả thêm thiết bị mới trên CAD)
    if cat == "socket_wet":
        gen = [c for c in cb_list if c["category"] == "socket_general"]
        if gen:
            return gen[0]
    return None


def build_story_cb_routing(
    mep_in: MEPProjectInput,
    elec: Any,
    story_index: int,
    placements: List[Dict[str, Any]],
    socket_routing_mode: Optional[str] = None,
) -> Dict[str, Any]:
    """Tạo sơ đồ định tuyến ống & dây nhánh xuất phát chính xác từ từng CB của Tủ DB tầng."""
    mode = str(socket_routing_mode or getattr(mep_in, "socket_routing_mode", "ceiling") or "ceiling").lower()
    if mode not in ("ceiling", "floor"):
        mode = "ceiling"

    s_rooms = [r for r in mep_in.rooms if r.story_index == story_index]
    room_map = {r.room_id: r for r in s_rooms}
    z_ceil = round(max((float(r.ceiling_h_m) for r in s_rooms), default=2.90), 2)
    z_floor = 0.06  # Đi âm sàn +6cm trên cốt sàn hoàn thiện

    db_item = next((p for p in placements if p.get("symbol") == "db_panel"), None)
    db_x = round(float(db_item["x_m"]), 3) if db_item else 0.15
    db_y = round(float(db_item["y_m"]), 3) if db_item else round(mep_in.length_m * 0.50, 3)
    db_z = round(float(db_item["z_m"]), 3) if db_item else 1.50
    db_wall = str(db_item.get("wall_side", "west")) if db_item else "west"

    pnl = next((p for p in (getattr(elec, "db_panels", None) or []) if p.story_index == story_index), None)
    panel_id = pnl.panel_id if pnl is not None else ("DB-HM" if story_index == -1 else f"DB-T{story_index + 1}")

    cb_list: List[Dict[str, Any]] = []
    if pnl is not None:
        for c in pnl.circuits:
            st_meta = _CATEGORY_STYLE.get(c.category, _CATEGORY_STYLE["custom_dedicated"])
            rm_ids = sorted({str(sk.room_id) for sk in (getattr(c, "sockets", None) or []) if getattr(sk, "room_id", "")})
            # Bổ sung room_id từ kết quả chiếu sáng
            if c.category == "lighting":
                for rl in (getattr(elec, "lighting_results", None) or []):
                    if rl.story_index == story_index and any(fx.circuit_id == c.circuit_id for fx in rl.fixtures):
                        rm_ids.append(rl.room_id)
                rm_ids = sorted(set(rm_ids))
            cb_list.append(
                {
                    "circuit_id": c.circuit_id,
                    "category": c.category,
                    "sys_group": st_meta["group"],
                    "color": st_meta["color"],
                    "radius_m": st_meta["radius_m"],
                    "description": c.description,
                    "breaker_spec": f"{c.breaker_type} {c.poles} {c.in_a}A" + (" (30mA)" if c.rcd_ma == 30 else ""),
                    "cable_spec": c.cable_spec,
                    "conduit_mm": int(c.conduit_mm),
                    "rcd_ma": int(c.rcd_ma),
                    "phase": c.phase,
                    "room_ids": rm_ids,
                    "devices": [],
                }
            )

    cb_by_id = {c["circuit_id"]: c for c in cb_list}

    # Gán từng thiết bị vào đúng CB nguồn trên tủ DB
    for p in placements:
        if p.get("symbol") == "db_panel":
            continue
        cb = _infer_cb_for_device(p, cb_list, cb_by_id, room_map)
        if cb is None:
            sym = str(p.get("symbol") or "")
            cat = _SYM_TO_CAT.get(sym, "socket_general")
            st_meta = _CATEGORY_STYLE.get(cat, _CATEGORY_STYLE["socket_general"])
            rid = str(p.get("room_id") or "")
            syn_id = f"{panel_id}-{cat[:3].upper()}-{rid or len(cb_list) + 1}"
            if syn_id not in cb_by_id:
                cb = {
                    "circuit_id": syn_id,
                    "category": cat,
                    "sys_group": st_meta["group"],
                    "color": st_meta["color"],
                    "radius_m": st_meta["radius_m"],
                    "description": f"{st_meta['label']} ({rid or 'Bổ sung CAD'})",
                    "breaker_spec": "RCBO 1P+N 16A (30mA)" if cat in ("socket_wet", "kitchen_cooker", "water_heater", "laundry") else "MCB 1P+N 16A",
                    "cable_spec": "2x1.5 + 1x1.5E mm² Cu/PVC" if cat == "lighting" else "2x2.5 + 1x2.5E mm² Cu/PVC",
                    "conduit_mm": 20,
                    "rcd_ma": 30 if cat in ("socket_wet", "kitchen_cooker", "water_heater", "laundry") else 0,
                    "phase": "L1",
                    "room_ids": [rid] if rid else [],
                    "devices": [],
                }
                cb_list.append(cb)
                cb_by_id[syn_id] = cb
            else:
                cb = cb_by_id[syn_id]
        cb["devices"].append(p)
        # Đồng bộ ngược metadata CB lên placement để CAD 2D/3D hiển thị chính xác
        p["circuit_id"] = cb["circuit_id"]
        p["circuit_category"] = cb["category"]
        p["sys_group"] = cb["sys_group"]
        p["breaker_spec"] = cb["breaker_spec"]
        p["route_plane"] = resolve_route_plane(cb["category"], mode, float(p.get("z_m", 1.0) or 1.0))

    # Dựng các tuyến ống nhánh 3D riêng biệt cho từng CB xuất phát từ đúng đầu cực trên Tủ DB
    n_cb = max(1, len(cb_list))
    branches: List[Dict[str, Any]] = []
    breakers_summary: List[Dict[str, Any]] = []

    base_spine_x = max(0.28, min(mep_in.width_m - 0.28, db_x + (0.28 if db_x < mep_in.width_m * 0.5 else -0.28)))

    for idx_cb, cb in enumerate(cb_list):
        devs = cb["devices"]
        if not devs:
            continue
        cat = cb["category"]
        r_plane = resolve_route_plane(cat, mode, float(devs[0].get("z_m", 1.0) or 1.0))
        z_plane = z_ceil if r_plane == "ceiling" else z_floor

        # Lệch vị trí đầu cực CB trên tủ DB (mỗi CB tách ống rõ ràng, không đè chồng)
        slot_off = (idx_cb - (n_cb - 1) * 0.5) * 0.045
        if db_wall in ("west", "east"):
            tx, ty = db_x, max(0.10, min(mep_in.length_m - 0.10, db_y + slot_off))
        else:
            tx, ty = max(0.10, min(mep_in.width_m - 0.10, db_x + slot_off)), db_y

        # Hành lang trục riêng nhẹ cho từng CB để phân biệt trực quan trên 2D/3D
        cb_spine_x = round(max(0.20, min(mep_in.width_m - 0.20, base_spine_x + slot_off * 1.4)), 3)
        cb_segments: List[List[List[float]]] = []

        if cat == "lighting":
            # HỆ CHIẾU SÁNG (LUÔN ĐI TRẦN): CB -> lên trần -> chạy trục trần tới Công tắc từng phòng -> dây khiển lên trần nối chuỗi Đèn
            by_rm: Dict[str, List[Dict[str, Any]]] = {}
            for d in devs:
                by_rm.setdefault(str(d.get("room_id") or "_"), []).append(d)

            rm_order = sorted(
                by_rm.keys(),
                key=lambda rk: abs(
                    (sum(float(d["y_m"]) for d in by_rm[rk]) / max(1, len(by_rm[rk]))) - db_y
                ),
            )
            # Trục nguồn từ CB lên trần -> điểm phân nhánh hành lang
            trunk_pts = [[tx, ty, db_z], [tx, ty, z_ceil], [cb_spine_x, ty, z_ceil]]
            prev_y = ty
            for rk in rm_order:
                r_devs = by_rm[rk]
                switches = [d for d in r_devs if str(d.get("symbol", "")).startswith("sw_")]
                lights = [d for d in r_devs if d.get("symbol") in ("light_led", "light_tube")]
                lights.sort(key=lambda d: (float(d["y_m"]), float(d["x_m"])))

                anchor = switches[0] if switches else (lights[0] if lights else r_devs[0])
                ax, ay = float(anchor["x_m"]), float(anchor["y_m"])
                if abs(ay - prev_y) > 0.02:
                    trunk_pts.append([cb_spine_x, ay, z_ceil])
                    prev_y = ay

                # Rẽ ngang trên trần vào phòng -> thả đứng xuống Công tắc
                if switches:
                    sw0 = switches[0]
                    sx0, sy0, sz0 = float(sw0["x_m"]), float(sw0["y_m"]), float(sw0["z_m"])
                    cb_segments.append(_dedup_pts([[cb_spine_x, ay, z_ceil], [sx0, sy0, z_ceil], [sx0, sy0, sz0]]))
                    for sw_extra in switches[1:]:
                        sxe, sye, sze = float(sw_extra["x_m"]), float(sw_extra["y_m"]), float(sw_extra["z_m"])
                        cb_segments.append(_dedup_pts([[sx0, sy0, z_ceil], [sxe, sy0, z_ceil], [sxe, sye, z_ceil], [sxe, sye, sze]]))
                    # Từ hộp trần trên công tắc đi nối chuỗi qua tất cả các đèn của phòng
                    if lights:
                        chain = [[sx0, sy0, z_ceil]]
                        for lt in lights:
                            chain.append([float(lt["x_m"]), float(lt["y_m"]), z_ceil])
                        cb_segments.append(_dedup_pts(chain))
                elif lights:
                    chain = [[cb_spine_x, ay, z_ceil]]
                    for lt in lights:
                        chain.append([float(lt["x_m"]), float(lt["y_m"]), z_ceil])
                    cb_segments.append(_dedup_pts(chain))

            cb_segments.insert(0, _dedup_pts(trunk_pts))

        elif cat in ("socket_general", "socket_wet"):
            # HỆ Ổ CẮM (ĐI LÊN TRẦN HOẶC XUỐNG SÀN): CB -> lên trần/xuống sàn -> trục chính -> nối vòng qua từng ổ cắm
            ordered = sorted(devs, key=lambda d: (abs(float(d["y_m"]) - db_y), float(d["y_m"]), float(d["x_m"])))
            main_pts = [[tx, ty, db_z], [tx, ty, z_plane], [cb_spine_x, ty, z_plane]]
            for d in ordered:
                px, py, pz = float(d["x_m"]), float(d["y_m"]), float(d["z_m"])
                main_pts.append([cb_spine_x, py, z_plane])
                # Nhánh rẽ vuông góc từ trục tới đế âm ổ cắm + ống đứng lên/xuống cao độ Z
                cb_segments.append(_dedup_pts([[cb_spine_x, py, z_plane], [px, py, z_plane], [px, py, pz]]))
            cb_segments.insert(0, _dedup_pts(main_pts))

        else:
            # LỘ ĐỘNG LỰC RIÊNG TỪNG CB (Máy lạnh từng phòng, Bếp từ, Bình nóng lạnh, Máy giặt, EV, Tải tùy chỉnh)
            for d in devs:
                px, py, pz = float(d["x_m"]), float(d["y_m"]), float(d["z_m"])
                d_plane = resolve_route_plane(cat, mode, pz)
                d_z = z_ceil if d_plane == "ceiling" else z_floor
                radial = _dedup_pts([
                    [tx, ty, db_z],
                    [tx, ty, d_z],
                    [cb_spine_x, ty, d_z],
                    [cb_spine_x, py, d_z],
                    [px, py, d_z],
                    [px, py, pz],
                ])
                cb_segments.append(radial)

        cb_len = round(sum(_polyline_length(seg) for seg in cb_segments), 2)
        plane_vn = "Đi lên trần" if r_plane == "ceiling" else "Đi âm sàn"
        for seg_idx, seg in enumerate(cb_segments):
            if len(seg) < 2:
                continue
            branches.append(
                {
                    "circuit_id": cb["circuit_id"],
                    "seg_index": seg_idx,
                    "category": cat,
                    "sys_group": cb["sys_group"],
                    "route_plane": r_plane,
                    "color": cb["color"],
                    "radius_m": cb["radius_m"],
                    "conduit_mm": cb["conduit_mm"],
                    "title": f"{cb['circuit_id']} — {cb['description']}",
                    "spec": f"{cb['breaker_spec']} | {cb['cable_spec']} | Ống PVC D{cb['conduit_mm']} | {plane_vn}",
                    "pts_local": seg,
                }
            )

        breakers_summary.append(
            {
                "circuit_id": cb["circuit_id"],
                "category": cat,
                "sys_group": cb["sys_group"],
                "description": cb["description"],
                "breaker_spec": cb["breaker_spec"],
                "cable_spec": cb["cable_spec"],
                "conduit_mm": cb["conduit_mm"],
                "route_plane": r_plane,
                "route_plane_vn": plane_vn,
                "color": cb["color"],
                "device_count": len(devs),
                "device_ids": [str(d.get("id", "")) for d in devs],
                "conduit_length_m": cb_len,
            }
        )

    return {
        "panel_id": panel_id,
        "story_index": story_index,
        "socket_routing_mode": mode,
        "z_ceil_m": z_ceil,
        "z_floor_m": z_floor,
        "db_pos": [db_x, db_y, db_z],
        "breakers": breakers_summary,
        "branches": branches,
    }
