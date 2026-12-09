"""Mô hình 3D MEP tương tác bằng Three.js WebGL 60 FPS (cùng lớp dự phòng Plotly).

Tính năng Three.js WebGL:
- Kiến trúc & Kết cấu: Sàn từng tầng, cột lưới trục, tường bao & tường ngăn thật từ Bước 1 (thanh trượt độ mờ X-Ray).
- Cắt tầng độc lập (Story Slicer): Xem toàn nhà hoặc tách riêng từng tầng để kiểm tra đường dây trần & thả tường.
- Ống trụ 3D (CylinderGeometry): Cáp trục đứng MSB->DB, tuyến dây nhánh tới từng thiết bị, trục cấp lạnh PPR PN16,
  trục nước nóng NLMT PPR PN20, ống bơm đẩy, trục thoát phân D114, thoát xám D90, thông hơi D60 (+0.7m mái), thoát mưa.
- Thiết bị 3D chuẩn tọa độ CAD 2D: Tủ MSB/DB, đèn LED trần, ổ cắm/công tắc/ĐHKK/bình nóng lạnh, bể ngầm,
  bể tự hoại 3 ngăn, bồn nước mái trên chân đế và dàn ống chân không NLMT nghiêng.
- Điều khiển chuột mượt mà: Chuột trái xoay Orbit, chuột phải/Shift kéo Pan, cuộn bánh xe Zoom, click xem thông số.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List

import plotly.graph_objects as go
import streamlit as st

from core.mep.mep_cad_placements import build_story_cad_placements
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

    xs = [float(v) for v in (mep_in.grid_x_m or [0.0, mep_in.width_m])]
    ys = [float(v) for v in (mep_in.grid_y_m or [0.0, mep_in.length_m])]

    # 1. Tường bao & tường ngăn thật
    walls_3d: List[Dict[str, Any]] = []
    for w in (getattr(mep_in, "wall_segments", None) or []):
        si = int(w.get("story_index", 0) or 0)
        z0 = z_map.get(si, 0.0)
        h_st = float(mep_in.story_heights_m[si]) if 0 <= si < len(mep_in.story_heights_m) else 3.2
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

        z_route = round(z1 - 0.12, 2)
        for p in pl_list:
            sym = str(p.get("symbol", ""))
            px, py = float(p.get("x_m", 0.0)), float(p.get("y_m", 0.0))
            pz = round(z0 + float(p.get("z_m", 1.2)), 2)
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
                    "spec": f"Phòng {p.get('room_id')} • Cao độ +{p.get('z_m')}m • Lộ {p.get('circuit_id') or 'DB'}",
                }
            )
            if sym != "db_panel":
                pipes_3d.append(
                    {
                        "layer": "elec",
                        "story": si,
                        "pts": [[db_x, db_y, db_z], [db_x, db_y, z_route], [px, py, z_route], [px, py, pz]],
                        "r": 0.014,
                        "color": "#fbbf24" if sym in ("light_led", "light_tube", "sw_1way", "sw_2way", "sw_3way") else "#38bdf8",
                        "title": f"Ống PVC D20 → {p.get('id')}",
                        "spec": f"Tuyến dây 3D từ tủ DB ({st_m['name']})",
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
    }


def build_mep_3d_webgl_html(
    full_res: MEPFullDesignResult,
    default_show_structure: bool = True,
    default_show_electrical: bool = True,
    default_show_water: bool = True,
    default_show_drainage: bool = True,
    height: int = 640,
) -> str:
    """Sinh HTML Three.js WebGL 60 FPS tương tác 3D MEP + Kết cấu."""
    scene_data = _build_mep_webgl_scene_payload(full_res)
    scene_json = json.dumps(scene_data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    tpl = r"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8" />
<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r147/three.min.js" onerror="var s=document.createElement('script');s.src='https://cdn.jsdelivr.net/npm/three@0.147.0/build/three.min.js';document.head.appendChild(s);"></script>
<style>
  * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
  body { margin: 0; padding: 0; background: #0b1220; color: #f1f5f9; overflow: hidden; }
  .wrap { display: flex; flex-direction: column; height: __HEIGHT__px; border: 1px solid #1e293b; border-radius: 10px; overflow: hidden; background: #0b1220; }
  .bar {
    display: flex; flex-wrap: wrap; align-items: center; gap: 8px;
    padding: 7px 11px; background: #111c33; border-bottom: 1px solid #1e293b; font-size: 11.8px;
  }
  .bar label { display: inline-flex; align-items: center; gap: 4px; cursor: pointer; user-select: none; }
  .dot { width: 9px; height: 9px; border-radius: 2px; display: inline-block; }
  select, button {
    background: #0f172a; color: #f1f5f9; border: 1px solid #334155; border-radius: 5px;
    padding: 3px 8px; font-size: 11.5px; cursor: pointer;
  }
  button:hover { border-color: #38bdf8; }
  #stage { position: relative; flex: 1; min-height: 0; }
  canvas { width: 100%; height: 100%; display: block; }
  #hud {
    position: absolute; top: 10px; left: 10px; z-index: 20; max-width: 330px;
    background: rgba(15, 23, 42, 0.90); border: 1px solid #38bdf8; border-radius: 8px;
    padding: 8px 11px; font-size: 11.5px; backdrop-filter: blur(4px);
  }
  .foot {
    padding: 5px 11px; background: #111c33; border-top: 1px solid #1e293b;
    font-size: 11px; color: #94a3b8; display: flex; justify-content: space-between;
  }
</style>
</head>
<body>
<div class="wrap">
  <div class="bar">
    <label><input type="checkbox" id="chkStruct" __CHK_ST__ /> <span class="dot" style="background:#94a3b8"></span>Kết cấu & Tường</label>
    <label><input type="checkbox" id="chkElec" __CHK_EL__ /> <span class="dot" style="background:#facc15"></span>Hệ thống Điện</label>
    <label><input type="checkbox" id="chkWater" __CHK_WA__ /> <span class="dot" style="background:#38bdf8"></span>Cấp nước</label>
    <label><input type="checkbox" id="chkDrain" __CHK_DR__ /> <span class="dot" style="background:#a855f7"></span>Thoát nước</label>
    <span style="color:#475569">|</span>
    <span>X-Ray mờ: <input type="range" id="rngXray" min="5" max="75" value="22" style="width:72px;vertical-align:middle;" /></span>
    <span>Tầng: <select id="selStory"></select></span>
    <div style="flex:1"></div>
    <button id="btnViewIso">🧊 Phối cảnh</button>
    <button id="btnViewTop">📐 Mặt bằng</button>
    <button id="btnViewFront">🏢 Mặt đứng</button>
  </div>
  <div id="stage">
    <div id="hud"><b>Mô hình 3D MEP WebGL (Three.js)</b><br><span style="color:#94a3b8">Click trực tiếp lên tủ điện, thiết bị, ống nước hoặc bể chứa để xem thông số kỹ thuật.</span></div>
  </div>
  <div class="foot">
    <span>🖱️ <b>Chuột trái:</b> Xoay 360° &nbsp;|&nbsp; <b>Chuột phải / Shift+kéo:</b> Di chuyển &nbsp;|&nbsp; <b>Cuộn chuột:</b> Phóng to/thu nhỏ</span>
    <span id="statTxt">Three.js WebGL 60 FPS</span>
  </div>
</div>

<script>
(function() {
  const DATA = __SCENE_JSON__;
  const stage = document.getElementById("stage");
  const hud = document.getElementById("hud");
  const selStory = document.getElementById("selStory");

  // Populate story slicer
  const optAll = document.createElement("option");
  optAll.value = "all"; optAll.textContent = "Tất cả các tầng";
  selStory.appendChild(optAll);
  (DATA.stories || []).forEach(st => {
    const o = document.createElement("option");
    o.value = String(st.index);
    o.textContent = st.name;
    selStory.appendChild(o);
  });

  if (typeof THREE === "undefined") {
    stage.innerHTML = `<div style="padding:20px;color:#cbd5e1;">Đang chạy ở chế độ ngoại tuyến (không tải được Three.js CDN) — Dữ liệu 3D đã sẵn sàng (${DATA.devices.length} thiết bị, ${DATA.pipes.length} tuyến ống).</div>`;
    return;
  }

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x0b1220);

  const camera = new THREE.PerspectiveCamera(44, stage.clientWidth / Math.max(1, stage.clientHeight), 0.1, 250);
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setSize(stage.clientWidth, stage.clientHeight);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  stage.appendChild(renderer.domElement);

  // Lights
  scene.add(new THREE.AmbientLight(0xffffff, 0.72));
  const dir1 = new THREE.DirectionalLight(0xffffff, 0.75);
  dir1.position.set(18, 28, 22);
  scene.add(dir1);
  const dir2 = new THREE.DirectionalLight(0x93c5fd, 0.35);
  dir2.position.set(-15, 12, -18);
  scene.add(dir2);

  // Coordinate mapping: CAD (x_m, y_m, z_m) -> Three.js (X = x_m - W/2, Y = z_m, Z = y_m - L/2)
  const cx0 = DATA.width_m * 0.5;
  const cy0 = DATA.length_m * 0.5;
  const to3 = (x, y, z) => new THREE.Vector3(x - cx0, z, y - cy0);

  // Ground grid
  const gridHelper = new THREE.GridHelper(Math.max(24, DATA.length_m + 10), 24, 0x334155, 0x1e293b);
  gridHelper.position.y = DATA.z_min - 0.05;
  scene.add(gridHelper);

  const grpStruct = new THREE.Group();
  const grpElec = new THREE.Group();
  const grpWater = new THREE.Group();
  const grpDrain = new THREE.Group();
  scene.add(grpStruct, grpElec, grpWater, grpDrain);

  const structMaterials = [];
  const pickables = [];

  // 1. Build Structure (Slabs, Columns, Real Walls)
  const slabMat = new THREE.MeshPhongMaterial({ color: 0x64748b, transparent: true, opacity: 0.22, depthWrite: false });
  structMaterials.push(slabMat);
  (DATA.stories || []).forEach(st => {
    const slabGeo = new THREE.BoxGeometry(DATA.width_m, 0.12, DATA.length_m);
    const mesh = new THREE.Mesh(slabGeo, slabMat);
    mesh.position.set(0, st.z0, 0);
    mesh.userData = { story: st.index };
    grpStruct.add(mesh);
  });
  // Roof slab
  const roofMesh = new THREE.Mesh(new THREE.BoxGeometry(DATA.width_m, 0.12, DATA.length_m), slabMat);
  roofMesh.position.set(0, DATA.z_roof, 0);
  roofMesh.userData = { story: "all" };
  grpStruct.add(roofMesh);

  // Columns
  const colMat = new THREE.MeshPhongMaterial({ color: 0x94a3b8, transparent: true, opacity: 0.35 });
  structMaterials.push(colMat);
  const totH = DATA.z_roof - DATA.z_min;
  (DATA.xs || []).forEach(gx => {
    (DATA.ys || []).forEach(gy => {
      const col = new THREE.Mesh(new THREE.BoxGeometry(0.22, totH, 0.22), colMat);
      col.position.set(gx - cx0, DATA.z_min + totH * 0.5, gy - cy0);
      col.userData = { story: "all" };
      grpStruct.add(col);
    });
  });

  // Real walls from Step 1
  const wallMat = new THREE.MeshPhongMaterial({ color: 0xcbd5e1, transparent: true, opacity: 0.18, depthWrite: false });
  structMaterials.push(wallMat);
  (DATA.walls || []).forEach(w => {
    const dx = w.x1 - w.x0, dy = w.y1 - w.y0;
    const len = Math.hypot(dx, dy);
    if (len < 0.05) return;
    const wMesh = new THREE.Mesh(new THREE.BoxGeometry(len, w.h, w.th), wallMat);
    wMesh.position.set((w.x0 + w.x1) * 0.5 - cx0, w.z0 + w.h * 0.5, (w.y0 + w.y1) * 0.5 - cy0);
    wMesh.rotation.y = -Math.atan2(dy, dx);
    wMesh.userData = { story: w.story };
    grpStruct.add(wMesh);
  });

  // 2. Build 3D Cylindrical Pipes & Conduits
  function addPipeSegment(p0, p1, r, colorHex, layerGrp, meta) {
    const v0 = to3(p0[0], p0[1], p0[2]);
    const v1 = to3(p1[0], p1[1], p1[2]);
    const dir = new THREE.Vector3().subVectors(v1, v0);
    const len = dir.length();
    if (len < 0.01) return;
    const geo = new THREE.CylinderGeometry(r, r, len, 10);
    const mat = new THREE.MeshPhongMaterial({ color: new THREE.Color(colorHex) });
    const mesh = new THREE.Mesh(geo, mat);
    mesh.position.copy(v0).addScaledVector(dir, 0.5);
    mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.normalize());
    mesh.userData = meta;
    layerGrp.add(mesh);
    pickables.push(mesh);
  }

  (DATA.pipes || []).forEach(p => {
    const grp = p.layer === "elec" ? grpElec : (p.layer === "water" ? grpWater : grpDrain);
    const pts = p.pts || [];
    for (let i = 0; i < pts.length - 1; i++) {
      addPipeSegment(pts[i], pts[i + 1], p.r || 0.02, p.color || "#38bdf8", grp, {
        story: p.story, title: p.title, spec: p.spec
      });
    }
  });

  // 3. Build 3D Equipment & Placed CAD Devices
  (DATA.devices || []).forEach(d => {
    const grp = d.layer === "elec" ? grpElec : (d.layer === "water" ? grpWater : grpDrain);
    const mat = new THREE.MeshPhongMaterial({ color: new THREE.Color(d.color || "#38bdf8") });
    let geo;
    if (d.kind === "tank_box") {
      geo = new THREE.BoxGeometry(d.w || 1.4, d.h || 1.3, d.l || 2.0);
    } else if (d.kind === "cylinder_tank") {
      geo = new THREE.CylinderGeometry(0.62, 0.62, 1.45, 20);
    } else if (d.kind === "solar") {
      geo = new THREE.BoxGeometry(1.5, 0.45, 1.8);
    } else if (d.kind === "panel") {
      geo = new THREE.BoxGeometry(0.35, 0.55, 0.16);
    } else if (d.kind === "light_led" || d.kind === "light_tube") {
      geo = new THREE.CylinderGeometry(0.14, 0.14, 0.05, 14);
    } else {
      geo = new THREE.BoxGeometry(0.18, 0.18, 0.12);
    }
    const mesh = new THREE.Mesh(geo, mat);
    mesh.position.copy(to3(d.x, d.y, d.z));
    if (d.kind === "solar") mesh.rotation.z = 0.38;
    mesh.userData = { story: d.story, title: d.title, spec: d.spec };
    grp.add(mesh);
    pickables.push(mesh);
  });

  // Spherical Camera Controller (Orbit + Pan + Zoom)
  let sph = { radius: Math.max(16, DATA.length_m * 1.35), theta: 0.72, phi: 1.05 };
  let target = new THREE.Vector3(0, DATA.z_roof * 0.45, 0);
  let dragMode = null, prevPt = { x: 0, y: 0 }, downPt = { x: 0, y: 0 };

  function updateCamera() {
    sph.phi = Math.max(0.15, Math.min(Math.PI - 0.15, sph.phi));
    sph.radius = Math.max(3.5, Math.min(90, sph.radius));
    camera.position.set(
      target.x + sph.radius * Math.sin(sph.phi) * Math.sin(sph.theta),
      target.y + sph.radius * Math.cos(sph.phi),
      target.z + sph.radius * Math.sin(sph.phi) * Math.cos(sph.theta)
    );
    camera.lookAt(target);
  }
  updateCamera();

  const dom = renderer.domElement;
  dom.addEventListener("contextmenu", e => e.preventDefault());
  dom.addEventListener("mousedown", e => {
    prevPt = { x: e.clientX, y: e.clientY };
    downPt = { x: e.clientX, y: e.clientY };
    dragMode = (e.button === 2 || e.button === 1 || e.shiftKey) ? "pan" : "orbit";
  });
  window.addEventListener("mousemove", e => {
    if (!dragMode) return;
    const dx = e.clientX - prevPt.x, dy = e.clientY - prevPt.y;
    prevPt = { x: e.clientX, y: e.clientY };
    if (dragMode === "orbit") {
      sph.theta -= dx * 0.008;
      sph.phi -= dy * 0.008;
    } else {
      const panSpd = sph.radius * 0.0014;
      target.x -= dx * panSpd * Math.cos(sph.theta);
      target.z += dx * panSpd * Math.sin(sph.theta);
      target.y += dy * panSpd;
    }
    updateCamera();
  });
  window.addEventListener("mouseup", e => {
    const moved = Math.hypot(e.clientX - downPt.x, e.clientY - downPt.y);
    dragMode = null;
    if (moved < 4 && e.target === dom) {
      const rect = dom.getBoundingClientRect();
      const mouse = new THREE.Vector2(
        ((e.clientX - rect.left) / rect.width) * 2 - 1,
        -((e.clientY - rect.top) / rect.height) * 2 + 1
      );
      const ray = new THREE.Raycaster();
      ray.setFromCamera(mouse, camera);
      const hits = ray.intersectObjects(pickables.filter(m => m.visible && m.parent.visible), false);
      if (hits.length > 0 && hits[0].object.userData.title) {
        const u = hits[0].object.userData;
        hud.innerHTML = `<b style="color:#38bdf8">${u.title}</b><br><span>${u.spec || ""}</span>`;
      }
    }
  });
  dom.addEventListener("wheel", e => {
    e.preventDefault();
    sph.radius *= (e.deltaY > 0 ? 1.12 : 0.89);
    updateCamera();
  }, { passive: false });

  // UI Bindings
  document.getElementById("chkStruct").onchange = e => { grpStruct.visible = e.target.checked; };
  document.getElementById("chkElec").onchange = e => { grpElec.visible = e.target.checked; };
  document.getElementById("chkWater").onchange = e => { grpWater.visible = e.target.checked; };
  document.getElementById("chkDrain").onchange = e => { grpDrain.visible = e.target.checked; };
  document.getElementById("rngXray").oninput = e => {
    const op = Number(e.target.value) / 100.0;
    structMaterials.forEach(m => { m.opacity = op; });
  };
  selStory.onchange = () => {
    const v = selStory.value;
    [grpStruct, grpElec, grpWater, grpDrain].forEach(g => {
      g.children.forEach(ch => {
        const st = ch.userData ? ch.userData.story : "all";
        ch.visible = (v === "all" || st === "all" || String(st) === v);
      });
    });
  };
  document.getElementById("btnViewIso").onclick = () => { sph = { radius: Math.max(16, DATA.length_m * 1.35), theta: 0.72, phi: 1.05 }; target.set(0, DATA.z_roof * 0.45, 0); updateCamera(); };
  document.getElementById("btnViewTop").onclick = () => { sph = { radius: Math.max(18, DATA.length_m * 1.45), theta: 0.0, phi: 0.16 }; target.set(0, DATA.z_roof * 0.45, 0); updateCamera(); };
  document.getElementById("btnViewFront").onclick = () => { sph = { radius: Math.max(16, DATA.length_m * 1.35), theta: 0.0, phi: 1.48 }; target.set(0, DATA.z_roof * 0.45, 0); updateCamera(); };

  window.addEventListener("resize", () => {
    camera.aspect = stage.clientWidth / Math.max(1, stage.clientHeight);
    camera.updateProjectionMatrix();
    renderer.setSize(stage.clientWidth, stage.clientHeight);
  });

  function animate() {
    requestAnimationFrame(animate);
    renderer.render(scene, camera);
  }
  animate();
})();
</script>
</body>
</html>
"""
    return (
        tpl.replace("__HEIGHT__", str(height))
        .replace("__SCENE_JSON__", scene_json)
        .replace("__CHK_ST__", "checked" if default_show_structure else "")
        .replace("__CHK_EL__", "checked" if default_show_electrical else "")
        .replace("__CHK_WA__", "checked" if default_show_water else "")
        .replace("__CHK_DR__", "checked" if default_show_drainage else "")
    )


def render_mep_3d_webgl_viewer(
    full_res: MEPFullDesignResult,
    show_structure: bool = True,
    show_electrical: bool = True,
    show_water: bool = True,
    show_drainage: bool = True,
    height: int = 640,
) -> None:
    """Hiển thị trình xem 3D MEP Three.js WebGL trực tiếp trong Streamlit."""
    html_str = build_mep_3d_webgl_html(
        full_res=full_res,
        default_show_structure=show_structure,
        default_show_electrical=show_electrical,
        default_show_water=show_water,
        default_show_drainage=show_drainage,
        height=height,
    )
    st.iframe(html_str, height=height + 6)


def plot_mep_3d_overlay(
    full_res: MEPFullDesignResult,
    show_structure: bool = True,
    show_electrical: bool = True,
    show_water: bool = True,
    show_drainage: bool = True,
) -> go.Figure:
    """Biểu đồ Plotly 3D đầy đủ 4 lớp (Kết cấu + Điện + Cấp nước + Thoát nước), tương thích ngược."""
    mep_in = full_res.mep_input
    elec = full_res.electrical
    fig = go.Figure()

    z_levels = []
    if mep_in.has_basement:
        z_levels.append(-mep_in.basement_depth_m)
    z_acc = 0.0
    z_map = {-1: -mep_in.basement_depth_m}
    for idx_s, h in enumerate(mep_in.story_heights_m):
        z_levels.append(round(z_acc, 2))
        z_map[idx_s] = round(z_acc, 2)
        z_acc += float(h)
    z_roof = round(z_acc, 2)
    z_levels.append(z_roof)

    xs = list(mep_in.grid_x_m or [0.0, mep_in.width_m])
    ys = list(mep_in.grid_y_m or [0.0, mep_in.length_m])

    # 1. Lớp khung Kết cấu mờ
    if show_structure:
        sx, sy, sz = [], [], []
        z_min = min(z_levels)
        for gx in xs:
            for gy in ys:
                sx.extend([gx, gx, None])
                sy.extend([gy, gy, None])
                sz.extend([z_min, z_roof, None])
        for zv in z_levels:
            for gy in ys:
                sx.extend([xs[0], xs[-1], None])
                sy.extend([gy, gy, None])
                sz.extend([zv, zv, None])
            for gx in xs:
                sx.extend([gx, gx, None])
                sy.extend([ys[0], ys[-1], None])
                sz.extend([zv, zv, None])
        fig.add_trace(
            go.Scatter3d(
                x=sx,
                y=sy,
                z=sz,
                mode="lines",
                line=dict(color="rgba(148, 163, 184, 0.45)", width=2.5),
                name="Khung Kết cấu (Cột/Dầm/Sàn)",
                hoverinfo="skip",
            )
        )

    # 2. Lớp Hệ thống Điện (MSB, trục đứng DB, đèn LED)
    if show_electrical:
        msb = elec.msb_panel
        db_pts_x = [msb.x_m] + [p_db.x_m for p_db in elec.db_panels]
        db_pts_y = [msb.y_m] + [p_db.y_m for p_db in elec.db_panels]
        db_pts_z = [1.5] + [z_map.get(p_db.story_index, 0.0) + 1.5 for p_db in elec.db_panels]
        db_lbls = [f"MSB ({msb.main_in_a}A)"] + [f"{p_db.panel_id} ({p_db.main_in_a}A)" for p_db in elec.db_panels]

        ex, ey, ez = [], [], []
        for p_db in elec.db_panels:
            pz = z_map.get(p_db.story_index, 0.0) + 1.5
            ex.extend([msb.x_m, p_db.x_m, p_db.x_m, None])
            ey.extend([msb.y_m, p_db.y_m, p_db.y_m, None])
            ez.extend([1.5, 1.5, pz, None])
        fig.add_trace(go.Scatter3d(x=ex, y=ey, z=ez, mode="lines", line=dict(color="#F59E0B", width=5), name="Trục cáp Điện (MSB → DB)"))
        fig.add_trace(
            go.Scatter3d(
                x=db_pts_x,
                y=db_pts_y,
                z=db_pts_z,
                mode="markers+text",
                marker=dict(size=7, color="#DC2626", symbol="square"),
                text=db_lbls,
                textposition="top center",
                name="Tủ điện MSB & DB tầng",
            )
        )
        lx, ly, lz = [], [], []
        for rl in elec.lighting_results:
            base_z = z_map.get(rl.story_index, 0.0)
            ceil_z = base_z + (mep_in.story_heights_m[rl.story_index] if 0 <= rl.story_index < len(mep_in.story_heights_m) else mep_in.basement_depth_m) - 0.25
            for fx in rl.fixtures:
                lx.append(fx.x_m)
                ly.append(fx.y_m)
                lz.append(round(ceil_z, 2))
        if lx:
            fig.add_trace(go.Scatter3d(x=lx, y=ly, z=lz, mode="markers", marker=dict(size=3.2, color="#FBBF24"), name=f"Đèn LED ({len(lx)} bộ)"))

    # 3. Lớp Hệ thống Cấp nước
    shafts = [n for n in mep_in.riser_nodes if n.node_type == "WATER_SHAFT"]
    sh_x = shafts[0].x_m if shafts else mep_in.width_m - 0.30
    sh_y = shafts[0].y_m if shafts else mep_in.length_m * 0.50
    z_ug = -mep_in.basement_depth_m - 1.0 if mep_in.has_basement else -1.4

    if show_water:
        fig.add_trace(
            go.Scatter3d(
                x=[sh_x, sh_x],
                y=[sh_y, sh_y],
                z=[z_ug, z_roof + 1.2],
                mode="lines",
                line=dict(color="#0284C7", width=6),
                name="Trục đứng Cấp nước Lạnh PPR",
            )
        )
        if mep_in.has_solar_water_heater:
            fig.add_trace(
                go.Scatter3d(
                    x=[sh_x - 0.20, sh_x - 0.20],
                    y=[sh_y, sh_y],
                    z=[0.8, z_roof + 1.0],
                    mode="lines",
                    line=dict(color="#EF4444", width=5),
                    name="Trục đứng Nước nóng NLMT",
                )
            )
        fig.add_trace(
            go.Scatter3d(
                x=[sh_x, max(0.8, sh_x - 1.2), mep_in.width_m * 0.35],
                y=[sh_y, sh_y, 2.2],
                z=[z_roof + 1.3, z_roof + 1.0, z_ug],
                mode="markers+text",
                marker=dict(size=9, color=["#0284C7", "#EF4444", "#0369A1"], symbol="diamond"),
                text=[f"Bồn mái {full_res.water_supply.roof_tank.volume_l}L", "NLMT", f"Bể ngầm {full_res.water_supply.underground_tank.volume_m3:.1f}m³"],
                name="Bồn mái / NLMT / Bể ngầm",
            )
        )

    # 4. Lớp Hệ thống Thoát nước
    if show_drainage:
        fig.add_trace(
            go.Scatter3d(
                x=[sh_x, sh_x, mep_in.width_m * 0.5],
                y=[sh_y + 0.25, sh_y + 0.25, sh_y + 1.4],
                z=[z_roof, z_ug, z_ug],
                mode="lines",
                line=dict(color="#7E22CE", width=6),
                name="Trục Thoát phân D114 → Bể phốt",
            )
        )
        fig.add_trace(
            go.Scatter3d(
                x=[sh_x, sh_x, sh_x],
                y=[sh_y - 0.25, sh_y - 0.25, 0.0],
                z=[z_roof, -0.6, -0.8],
                mode="lines",
                line=dict(color="#15803D", width=5),
                name="Trục Thoát nước xám → Hố ga",
            )
        )
        fig.add_trace(
            go.Scatter3d(
                x=[0.25, 0.25, None, mep_in.width_m - 0.25, mep_in.width_m - 0.25],
                y=[0.25, 0.25, None, mep_in.length_m - 0.25, mep_in.length_m - 0.25],
                z=[z_roof, 0.0, None, z_roof, 0.0],
                mode="lines",
                line=dict(color="#0EA5E9", width=4),
                name="Trục Thoát nước mưa mái",
            )
        )
        fig.add_trace(
            go.Scatter3d(
                x=[mep_in.width_m * 0.5],
                y=[sh_y + 1.4],
                z=[z_ug],
                mode="markers+text",
                marker=dict(size=10, color="#7E22CE", symbol="square"),
                text=[f"Bể tự hoại {full_res.drainage.septic_tank.volume_useful_m3:.1f}m³"],
                name="Bể tự hoại 3 ngăn",
            )
        )

    fig.update_layout(
        title="Mô hình 3D Hệ thống MEP chồng lớp Khung Kết cấu",
        scene=dict(xaxis_title="X (m)", yaxis_title="Y (m)", zaxis_title="Cao độ Z (m)", aspectmode="data"),
        height=620,
        margin=dict(l=0, r=0, t=42, b=0),
        legend=dict(orientation="h", yanchor="bottom", y=-0.05, x=0.0),
    )
    return fig
