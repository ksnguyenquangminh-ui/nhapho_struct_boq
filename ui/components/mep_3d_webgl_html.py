"""Trình kết xuất HTML/Three.js WebGL 60 FPS cho mô hình 3D MEP chồng khung Kết cấu."""

from __future__ import annotations

import json

import streamlit as st

from core.mep.mep_plumbing_models import MEPFullDesignResult
from ui.components.mep_3d_scene_payload import _build_mep_webgl_scene_payload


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

  // 1. Build Structure (Slabs, Columns, Beams, Real Walls — đồng bộ SSOT từ Sơ bộ toàn nhà)
  const slabMat = new THREE.MeshPhongMaterial({ color: 0x64748b, transparent: true, opacity: 0.24, depthWrite: false });
  const balcMat = new THREE.MeshPhongMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.24, depthWrite: false });
  const colMat = new THREE.MeshPhongMaterial({ color: 0x94a3b8, transparent: true, opacity: 0.42 });
  const beamMat = new THREE.MeshPhongMaterial({ color: 0x64748b, transparent: true, opacity: 0.36 });
  structMaterials.push(slabMat, balcMat, colMat, beamMat);

  const sg = DATA.struct_geometry || {};
  const hasRealStruct = Array.isArray(sg.slabs) && sg.slabs.length > 0;
  if (hasRealStruct) {
    (sg.slabs || []).forEach(sl => {
      const sw = Math.max(0.1, sl.x1 - sl.x0);
      const slen = Math.max(0.1, sl.y1 - sl.y0);
      const sth = Math.max(0.08, sl.thick || 0.12);
      const mesh = new THREE.Mesh(new THREE.BoxGeometry(sw, sth, slen), sl.kind === "balcony" ? balcMat : slabMat);
      mesh.position.set((sl.x0 + sl.x1) * 0.5 - cx0, sl.z0 - sth * 0.5, (sl.y0 + sl.y1) * 0.5 - cy0);
      mesh.userData = { story: sl.story, title: `Sàn ${sl.bay_key} — ${sl.label || ""}`, spec: `Dày ${Math.round(sth * 1000)} mm • Cos +${Number(sl.z0).toFixed(2)}m` };
      grpStruct.add(mesh);
    });
    (sg.columns || []).forEach(c => {
      const cw = Math.max(0.12, c.x1 - c.x0);
      const cl = Math.max(0.12, c.y1 - c.y0);
      const ch = Math.max(0.2, c.z1 - c.z0);
      const mesh = new THREE.Mesh(new THREE.BoxGeometry(cw, ch, cl), colMat);
      mesh.position.set((c.x0 + c.x1) * 0.5 - cx0, (c.z0 + c.z1) * 0.5, (c.y0 + c.y1) * 0.5 - cy0);
      mesh.userData = { story: c.story, title: `Cột ${c.axis}`, spec: `${c.b_mm}×${c.h_mm} mm` };
      grpStruct.add(mesh);
    });
    (sg.beams || []).forEach(b => {
      const bw = Math.max(0.10, b.x1 - b.x0);
      const bl = Math.max(0.10, b.y1 - b.y0);
      const bh = Math.max(0.15, b.z1 - b.z0);
      const mesh = new THREE.Mesh(new THREE.BoxGeometry(bw, bh, bl), beamMat);
      mesh.position.set((b.x0 + b.x1) * 0.5 - cx0, (b.z0 + b.z1) * 0.5, (b.y0 + b.y1) * 0.5 - cy0);
      mesh.userData = { story: b.story, title: `Dầm ${b.label || ""}`, spec: `${b.b_mm}×${b.h_mm} mm` };
      grpStruct.add(mesh);
    });
  } else {
    (DATA.stories || []).forEach(st => {
      const slabGeo = new THREE.BoxGeometry(DATA.width_m, 0.12, DATA.length_m);
      const mesh = new THREE.Mesh(slabGeo, slabMat);
      mesh.position.set(0, st.z0, 0);
      mesh.userData = { story: st.index };
      grpStruct.add(mesh);
    });
    const roofMesh = new THREE.Mesh(new THREE.BoxGeometry(DATA.width_m, 0.12, DATA.length_m), slabMat);
    roofMesh.position.set(0, DATA.z_roof, 0);
    roofMesh.userData = { story: "all" };
    grpStruct.add(roofMesh);
    const totH = DATA.z_roof - DATA.z_min;
    (DATA.xs || []).forEach(gx => {
      (DATA.ys || []).forEach(gy => {
        const col = new THREE.Mesh(new THREE.BoxGeometry(0.22, totH, 0.22), colMat);
        col.position.set(gx - cx0, DATA.z_min + totH * 0.5, gy - cy0);
        col.userData = { story: "all" };
        grpStruct.add(col);
      });
    });
  }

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
