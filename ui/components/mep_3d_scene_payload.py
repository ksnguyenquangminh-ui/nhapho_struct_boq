"""Bộ dựng dữ liệu không gian 3D MEP (kết cấu, tường thật, ống trụ, thiết bị CAD) cho Three.js WebGL."""

from __future__ import annotations

from typing import Any, Dict, List

from core.mep.mep_cad_placements import build_story_cad_placements
from core.mep.mep_circuit_routing import build_story_cb_routing
from core.mep.mep_plumbing_models import MEPFullDesignResult


def _build_mep_webgl_scene_payload(full_res: MEPFullDesignResult) -> Dict[str, Any]:
    """Chuẩn bị dữ liệu hình học 3D cho trình kết xuất Three.js WebGL."""
    mep_in = full_res.mep_input
    elec = full_res.electrical
    ws = full_res.water_supply
    dr = full_res.drainage

    z_map: Dict[int, float] = {}
    stories_meta: List[Dict[str, Any]] = []
    if mep_in.has_basement:
        z_bm = round(-float(mep_in.basement_depth_m), 2)
        z_map[-1] = z_bm
        stories_meta.append({"index": -1, "name": "Tầng hầm", "z0": z_bm, "z1": 0.0})

    z_acc = 0.0
    for idx, h in enumerate(mep_in.story_heights_m):
        z0 = round(z_acc, 2)
        z1 = round(z_acc + float(h), 2)
        z_map[idx] = z0
        s_name = next((r.story_name for r in mep_in.rooms if r.story_index == idx), f"Tầng {idx + 1}")
        stories_meta.append({"index": idx, "name": s_name, "z0": z0, "z1": z1})
        z_acc += float(h)
    z_roof = round(z_acc, 2)
    n_st_base = len(mep_in.story_heights_m)
    if any(r.story_index == n_st_base for r in mep_in.rooms):
        z_map[n_st_base] = z_roof
        stories_meta.append({"index": n_st_base, "name": "Sân thượng / Tầng Mái", "z0": z_roof, "z1": round(z_roof + 2.8, 2)})

    xs = [float(v) for v in (mep_in.grid_x_m or [0.0, mep_in.width_m])]
    ys = [float(v) for v in (mep_in.grid_y_m or [0.0, mep_in.length_m])]

    # 1. Tường bao & tường ngăn thật
    walls_3d: List[Dict[str, Any]] = []
    for w in (getattr(mep_in, "wall_segments", None) or []):
        si = int(w.get("story_index", 0) or 0)
        z0 = z_map.get(si, 0.0)
        h_st = float(mep_in.story_heights_m[si]) if 0 <= si < len(mep_in.story_heights_m) else (1.4 if si >= len(mep_in.story_heights_m) else 2.8)
        walls_3d.append(
            {
                "story": si,
                "x0": float(w["x0_m"]),
                "y0": float(w["y0_m"]),
                "x1": float(w["x1_m"]),
                "y1": float(w["y1_m"]),
                "z0": z0,
                "h": round(max(2.2, h_st - 0.35), 2),
                "th": round(max(0.10, int(w.get("thickness_mm", 100) or 100) / 1000.0), 2),
            }
        )

    # 2. Thiết bị điện đặt theo tọa độ 3D thực tế từ CAD 2D
    devices_3d: List[Dict[str, Any]] = []
    pipes_3d: List[Dict[str, Any]] = []

    # Tủ tổng MSB
    msb = elec.msb_panel
    devices_3d.append(
        {
            "id": "MSB",
            "layer": "elec",
            "kind": "panel",
            "story": 0,
            "x": round(msb.x_m, 3),
            "y": round(msb.y_m, 3),
            "z": 1.50,
            "color": "#ef4444",
            "title": f"Tủ điện tổng MSB ({msb.phase_mode} — {msb.main_in_a}A)",
            "spec": f"{msb.main_breaker_type} {msb.main_poles} {msb.main_in_a}A | {msb.feeder_cable_spec}",
        }
    )

    for st_m in stories_meta:
        si = int(st_m["index"])
        z0 = float(st_m["z0"])
        z1 = float(st_m["z1"])
        pl_list = build_story_cad_placements(mep_in, full_res, si)
        db_it = next((p for p in pl_list if p.get("symbol") == "db_panel"), None)
        db_x = float(db_it["x_m"]) if db_it else 0.25
        db_y = float(db_it["y_m"]) if db_it else mep_in.length_m * 0.5
        db_z = round(z0 + (float(db_it["z_m"]) if db_it else 1.50), 2)

        # Cáp trục đứng từ MSB -> DB tầng
        pipes_3d.append(
            {
                "layer": "elec",
                "story": si,
                "pts": [[msb.x_m, msb.y_m, 1.5], [db_x, db_y, 1.5], [db_x, db_y, db_z]],
                "r": 0.032,
                "color": "#f59e0b",
                "title": f"Cáp trục cấp {db_it['label'] if db_it else 'DB'}",
                "spec": "Trục động lực từ MSB",
            }
        )

        cb_route = build_story_cb_routing(mep_in, elec, si, pl_list)
        col_map = {
            "db_panel": "#ef4444",
            "light_led": "#facc15",
            "light_tube": "#fde047",
            "sw_1way": "#34d399",
            "sw_2way": "#2dd4bf",
            "sw_3way": "#22d3ee",
            "socket_double": "#38bdf8",
            "socket_wet": "#f87171",
            "ac_unit": "#a78bfa",
            "cooker": "#fb923c",
            "water_heater": "#fb7185",
            "washing_machine": "#06b6d4",
        }
        for p in pl_list:
            sym = str(p.get("symbol", ""))
            px, py = float(p.get("x_m", 0.0)), float(p.get("y_m", 0.0))
            pz = round(z0 + float(p.get("z_m", 1.2)), 2)
            r_vn = "Đi trần" if p.get("route_plane", "ceiling") == "ceiling" else "Đi âm sàn"
            devices_3d.append(
                {
                    "id": str(p.get("id", "")),
                    "layer": "elec",
                    "kind": sym,
                    "story": si,
                    "x": px,
                    "y": py,
                    "z": pz,
                    "color": col_map.get(sym, "#38bdf8"),
                    "title": f"{p.get('id')} — {p.get('label')}",
                    "spec": f"Phòng {p.get('room_id')} • +{p.get('z_m')}m • CB {p.get('circuit_id') or 'DB'} ({p.get('breaker_spec') or r_vn})",
                }
            )
        # Tuyến ống nhánh xuất phát riêng theo từng CB từ Tủ DB tầng
        for br in cb_route["branches"]:
            pts_world = [[pt[0], pt[1], round(z0 + pt[2], 3)] for pt in br["pts_local"]]
            pipes_3d.append(
                {
                    "layer": "elec",
                    "sys_group": br["sys_group"],
                    "circuit_id": br["circuit_id"],
                    "route_plane": br["route_plane"],
                    "story": si,
                    "pts": pts_world,
                    "r": br["radius_m"],
                    "color": br["color"],
                    "title": br["title"],
                    "spec": br["spec"],
                }
            )

    # 3. Hệ thống Cấp nước & Thoát nước 3D
    shafts = [n for n in mep_in.riser_nodes if n.node_type == "WATER_SHAFT"]
    sh_x = shafts[0].x_m if shafts else mep_in.width_m - 0.30
    sh_y = shafts[0].y_m if shafts else mep_in.length_m * 0.50
    z_ug = round(-float(mep_in.basement_depth_m) - 1.1 if mep_in.has_basement else -1.35, 2)

    # Trục cấp lạnh, cấp nóng, bơm đẩy
    pipes_3d.append(
        {
            "layer": "water",
            "story": "all",
            "pts": [[sh_x, sh_y, 0.4], [sh_x, sh_y, z_roof + 1.2]],
            "r": 0.032,
            "color": "#0284c7",
            "title": "Trục đứng Cấp nước Lạnh PPR PN16",
            "spec": f"Lưu lượng đỉnh Q = {ws.peak_flow_l_s:.2f} L/s",
        }
    )
    pipes_3d.append(
        {
            "layer": "water",
            "story": "all",
            "pts": [[mep_in.width_m * 0.35, 2.2, z_ug], [sh_x - 0.25, sh_y, 0.2], [sh_x - 0.25, sh_y, z_roof + 1.5]],
            "r": 0.026,
            "color": "#22c55e",
            "title": "Ống bơm đẩy từ Bể ngầm lên Bồn mái",
            "spec": ws.transfer_pump.model_spec,
        }
    )
    if mep_in.has_solar_water_heater:
        pipes_3d.append(
            {
                "layer": "water",
                "story": "all",
                "pts": [[max(0.8, sh_x - 1.3), sh_y, z_roof + 0.85], [sh_x - 0.14, sh_y, z_roof + 0.3], [sh_x - 0.14, sh_y, 0.8]],
                "r": 0.026,
                "color": "#ef4444",
                "title": "Trục đứng Nước nóng NLMT PPR PN20",
                "spec": f"Máy NLMT {ws.solar_heater.volume_l} L",
            }
        )

    # Bể ngầm, Bồn mái, NLMT
    devices_3d.extend(
        [
            {
                "id": "UG-TANK",
                "layer": "water",
                "kind": "tank_box",
                "story": -1 if mep_in.has_basement else 0,
                "x": round(mep_in.width_m * 0.35, 2),
                "y": 2.2,
                "z": z_ug,
                "w": ws.underground_tank.width_m,
                "l": ws.underground_tank.length_m,
                "h": 1.35,
                "color": "#0284c7",
                "title": f"Bể nước ngầm {ws.underground_tank.volume_m3:.1f} m³",
                "spec": ws.underground_tank.material_spec,
            },
            {
                "id": "ROOF-TANK",
                "layer": "water",
                "kind": "cylinder_tank",
                "story": len(mep_in.story_heights_m) - 1,
                "x": sh_x,
                "y": sh_y,
                "z": round(z_roof + 1.35, 2),
                "color": "#38bdf8",
                "title": f"Bồn nước mái Inox {ws.roof_tank.volume_l:,} L",
                "spec": ws.roof_tank.material_spec,
            },
        ]
    )
    if mep_in.has_solar_water_heater and ws.solar_heater.volume_l > 0:
        devices_3d.append(
            {
                "id": "SOLAR-NLMT",
                "layer": "water",
                "kind": "solar",
                "story": len(mep_in.story_heights_m) - 1,
                "x": round(max(0.9, sh_x - 1.35), 2),
                "y": sh_y,
                "z": round(z_roof + 0.90, 2),
                "color": "#f97316",
                "title": f"Máy nước nóng NLMT {ws.solar_heater.volume_l} L",
                "spec": ws.solar_heater.material_spec,
            }
        )

    # Thoát nước Đen, Xám, Thông hơi, Mưa & Bể tự hoại 3 ngăn
    sep_x = round(mep_in.width_m * 0.50, 2)
    sep_y = round(min(mep_in.length_m - 1.5, sh_y + 1.4), 2)
    pipes_3d.extend(
        [
            {
                "layer": "drain",
                "story": "all",
                "pts": [[sh_x + 0.14, sh_y, z_roof], [sh_x + 0.14, sh_y, z_ug + 0.4], [sep_x, sep_y, z_ug + 0.3], [sep_x, 0.0, z_ug + 0.2]],
                "r": 0.057,
                "color": "#a855f7",
                "title": "Trục & Ống gom Thoát phân uPVC D114",
                "spec": f"Q_đen = {dr.total_black_flow_l_s:.2f} L/s → Bể tự hoại 3 ngăn",
            },
            {
                "layer": "drain",
                "story": "all",
                "pts": [[sh_x + 0.28, sh_y - 0.12, z_roof], [sh_x + 0.28, sh_y - 0.12, -0.5], [sh_x + 0.28, 0.0, -0.65]],
                "r": 0.045,
                "color": "#10b981",
                "title": "Trục Thoát nước xám uPVC D90/114",
                "spec": f"Q_xám = {dr.total_grey_flow_l_s:.2f} L/s (+ Bẫy mỡ {dr.grease_trap_l}L)",
            },
            {
                "layer": "drain",
                "story": "all",
                "pts": [[sh_x + 0.14, sh_y + 0.16, z_ug + 0.6], [sh_x + 0.14, sh_y + 0.16, z_roof + 0.85]],
                "r": 0.030,
                "color": "#94a3b8",
                "title": f"Trục Thông hơi uPVC D{dr.vent_riser_dn_mm} (+0.85m mái)",
                "spec": "Chống hút xi-phông & thoát khí bể phốt",
            },
            {
                "layer": "drain",
                "story": "all",
                "pts": [[0.22, 0.22, z_roof], [0.22, 0.22, -0.3]],
                "r": 0.045,
                "color": "#0ea5e9",
                "title": f"Trục Thoát nước mưa 1 (uPVC D{dr.storm_riser_dn_mm})",
                "spec": f"Q_mưa = {dr.storm_flow_l_s:.2f} L/s",
            },
            {
                "layer": "drain",
                "story": "all",
                "pts": [[mep_in.width_m - 0.22, mep_in.length_m - 0.22, z_roof], [mep_in.width_m - 0.22, mep_in.length_m - 0.22, -0.3]],
                "r": 0.045,
                "color": "#0ea5e9",
                "title": f"Trục Thoát nước mưa 2 (uPVC D{dr.storm_riser_dn_mm})",
                "spec": f"Q_mưa = {dr.storm_flow_l_s:.2f} L/s",
            },
        ]
    )
    devices_3d.append(
        {
            "id": "SEPTIC-3C",
            "layer": "drain",
            "kind": "tank_box",
            "story": -1 if mep_in.has_basement else 0,
            "x": sep_x,
            "y": sep_y,
            "z": z_ug,
            "w": dr.septic_tank.width_m,
            "l": dr.septic_tank.length_m,
            "h": dr.septic_tank.total_depth_m,
            "color": "#9333ea",
            "title": f"Bể tự hoại 3 ngăn ({dr.septic_tank.volume_useful_m3:.2f} m³)",
            "spec": f"KT {dr.septic_tank.length_m}×{dr.septic_tank.width_m}×{dr.septic_tank.total_depth_m}m (50%–25%–25%)",
        }
    )

    return {
        "project_name": mep_in.project_name,
        "width_m": float(mep_in.width_m),
        "length_m": float(mep_in.length_m),
        "z_roof": z_roof,
        "z_min": min([0.0] + list(z_map.values())),
        "xs": xs,
        "ys": ys,
        "stories": stories_meta,
        "walls": walls_3d,
        "pipes": pipes_3d,
        "devices": devices_3d,
        "struct_geometry": dict(getattr(mep_in, "struct_geometry", None) or {}),
    }
