(function() {
  "use strict";

  function createCad3DEngine(opts) {
    const container = opts.container;
    const getState = opts.getState;
    const getSymMap = opts.getSymMap;
    const snapToRoomWall = opts.snapToRoomWall;
    const onSelect = opts.onSelect;
    const onMutate = opts.onMutate;
    const onPlaceAt = opts.onPlaceAt;

    let renderer = null;
    let scene = null;
    let camera = null;
    let animId = 0;
    let initialized = false;
    let active = false;

    let worldGroup = null;
    let wallGroup = null;
    let ceilingGroup = null;
    let conduitGroup = null;
    let deviceGroup = null;
    let pickFloorMesh = null;
    let devMeshes = [];
    let wallPickMeshes = [];

    let orbit = { theta: 0.72, phi: 0.92, radius: 14.0, target: { x: 0, y: 1.2, z: 0 } };
    let pointer = {
      down: false,
      mode: "none",
      btn: 0,
      startX: 0,
      startY: 0,
      moved: false,
      dragItem: null,
      dragStartZ: 0,
      dragPlane: null
    };

    let cfg3d = {
      xrayOpacity: 0.28,
      showCeiling: false,
      showWires: true,
      dragZMode: false
    };

    function to3D(xM, yM, zM) {
      const st = getState();
      return {
        x: xM - st.widthM * 0.5,
        y: zM,
        z: st.lengthM * 0.5 - yM
      };
    }

    function from3D(vx, vz) {
      const st = getState();
      return {
        x_m: vx + st.widthM * 0.5,
        y_m: st.lengthM * 0.5 - vz
      };
    }

    function wallRotY(wallSide) {
      switch (wallSide) {
        case "south": return Math.PI;
        case "north": return 0;
        case "west":  return Math.PI * 0.5;
        case "east":  return -Math.PI * 0.5;
        default:      return 0;
      }
    }

    function updateCamera() {
      if (!camera) return;
      const phi = Math.max(0.12, Math.min(Math.PI * 0.49, orbit.phi));
      const r = Math.max(2.2, Math.min(60.0, orbit.radius));
      orbit.phi = phi;
      orbit.radius = r;
      const tx = orbit.target.x, ty = orbit.target.y, tz = orbit.target.z;
      camera.position.set(
        tx + r * Math.sin(phi) * Math.sin(orbit.theta),
        ty + r * Math.cos(phi),
        tz + r * Math.sin(phi) * Math.cos(orbit.theta)
      );
      camera.lookAt(tx, ty, tz);
    }

    function setPresetView(preset) {
      const st = getState();
      const diag = Math.hypot(st.widthM, st.lengthM);
      orbit.target = { x: 0, y: Math.min(1.6, (st.storyHeightM || 3.2) * 0.42), z: 0 };
      if (preset === "top") {
        orbit.theta = 0.001;
        orbit.phi = 0.14;
        orbit.radius = Math.max(10.0, diag * 1.12);
      } else if (preset === "front") {
        orbit.theta = 0.0;
        orbit.phi = 1.38;
        orbit.radius = Math.max(8.5, diag * 0.95);
      } else {
        orbit.theta = 0.72;
        orbit.phi = 0.95;
        orbit.radius = Math.max(9.5, diag * 1.02);
      }
      updateCamera();
    }

    function clearGroup(grp) {
      while (grp.children.length > 0) {
        const ch = grp.children[0];
        grp.remove(ch);
        ch.traverse(obj => {
          if (obj.geometry) obj.geometry.dispose();
          if (obj.material) {
            if (Array.isArray(obj.material)) obj.material.forEach(m => m.dispose());
            else obj.material.dispose();
          }
        });
      }
    }

    function addPipeSegment(parent, p1, p2, radius, colorHex) {
      const THREE = window.THREE;
      const v1 = new THREE.Vector3(p1.x, p1.y, p1.z);
      const v2 = new THREE.Vector3(p2.x, p2.y, p2.z);
      const dist = v1.distanceTo(v2);
      if (dist < 0.01) return;
      const geom = new THREE.CylinderGeometry(radius, radius, dist, 8);
      const mat = new THREE.MeshStandardMaterial({
        color: colorHex,
        roughness: 0.4,
        metalness: 0.15,
        emissive: colorHex,
        emissiveIntensity: 0.14
      });
      const mesh = new THREE.Mesh(geom, mat);
      mesh.position.copy(v1).add(v2).multiplyScalar(0.5);
      mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), v2.clone().sub(v1).normalize());
      parent.add(mesh);
    }

    function buildDeviceMesh(item, isSelected) {
      const THREE = window.THREE;
      const symMap = getSymMap();
      const sp = symMap[item.symbol] || symMap.socket_double;
      const col = new THREE.Color(sp.color || "#38bdf8");
      const g = new THREE.Group();
      g.userData = { deviceId: item.id };

      const baseMat = new THREE.MeshStandardMaterial({
        color: col,
        roughness: 0.35,
        metalness: 0.25,
        emissive: isSelected ? new THREE.Color("#38bdf8") : col,
        emissiveIntensity: isSelected ? 0.55 : 0.16
      });
      const trimMat = new THREE.MeshStandardMaterial({
        color: isSelected ? "#e0f2fe" : "#f8fafc",
        roughness: 0.3,
        metalness: 0.1
      });

      switch (item.symbol) {
        case "light_led": {
          const disc = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.16, 0.04, 18), trimMat);
          const lens = new THREE.Mesh(
            new THREE.CylinderGeometry(0.12, 0.12, 0.045, 16),
            new THREE.MeshStandardMaterial({ color: "#fef08a", emissive: "#facc15", emissiveIntensity: 0.85 })
          );
          lens.position.y = -0.008;
          g.add(disc, lens);
          break;
        }
        case "light_tube": {
          const bar = new THREE.Mesh(new THREE.BoxGeometry(0.85, 0.05, 0.10), trimMat);
          const glow = new THREE.Mesh(
            new THREE.BoxGeometry(0.78, 0.03, 0.07),
            new THREE.MeshStandardMaterial({ color: "#fef9c3", emissive: "#fde047", emissiveIntensity: 0.8 })
          );
          glow.position.y = -0.025;
          g.add(bar, glow);
          break;
        }
        case "db_panel": {
          const box = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.52, 0.14), baseMat);
          const door = new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.44, 0.03), trimMat);
          door.position.z = 0.07;
          g.add(box, door);
          break;
        }
        case "ac_unit": {
          const body = new THREE.Mesh(new THREE.BoxGeometry(0.84, 0.26, 0.22), trimMat);
          const band = new THREE.Mesh(new THREE.BoxGeometry(0.78, 0.06, 0.04), baseMat);
          band.position.set(0, -0.06, 0.11);
          g.add(body, band);
          break;
        }
        case "cooker": {
          const hob = new THREE.Mesh(new THREE.BoxGeometry(0.68, 0.08, 0.42), new THREE.MeshStandardMaterial({ color: "#1e293b", roughness: 0.2 }));
          const z1 = new THREE.Mesh(new THREE.RingGeometry(0.07, 0.11, 18), new THREE.MeshBasicMaterial({ color: "#fb923c", side: THREE.DoubleSide }));
          z1.rotation.x = -Math.PI * 0.5;
          z1.position.set(-0.16, 0.045, 0);
          const z2 = z1.clone();
          z2.position.x = 0.16;
          g.add(hob, z1, z2);
          break;
        }
        case "water_heater": {
          const tank = new THREE.Mesh(new THREE.BoxGeometry(0.56, 0.30, 0.26), trimMat);
          const stripe = new THREE.Mesh(new THREE.BoxGeometry(0.50, 0.06, 0.03), baseMat);
          stripe.position.set(0, 0, 0.13);
          g.add(tank, stripe);
          break;
        }
        case "washing_machine": {
          const cab = new THREE.Mesh(new THREE.BoxGeometry(0.58, 0.78, 0.54), trimMat);
          const drum = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.18, 0.05, 18), baseMat);
          drum.rotation.x = Math.PI * 0.5;
          drum.position.set(0, -0.02, 0.27);
          g.add(cab, drum);
          break;
        }
        default: {
          const plate = new THREE.Mesh(new THREE.BoxGeometry(0.16, 0.12, 0.05), trimMat);
          const face = new THREE.Mesh(new THREE.BoxGeometry(0.11, 0.075, 0.03), baseMat);
          face.position.z = 0.024;
          g.add(plate, face);
          break;
        }
      }

      if (isSelected) {
        const ring = new THREE.Mesh(
          new THREE.TorusGeometry(0.32, 0.024, 10, 28),
          new THREE.MeshBasicMaterial({ color: "#38bdf8" })
        );
        if (sp.mount === "ceiling") ring.rotation.x = Math.PI * 0.5;
        g.add(ring);
      }

      const pos = to3D(item.x_m, item.y_m, item.z_m);
      g.position.set(pos.x, pos.y, pos.z);
      if (sp.mount !== "ceiling") {
        g.rotation.y = wallRotY(item.wall_side);
      } else if (item.rotation_deg) {
        g.rotation.y = (item.rotation_deg * Math.PI) / 180;
      }

      g.traverse(obj => {
        obj.userData.deviceId = item.id;
      });
      return g;
    }

    function rebuildScene() {
      if (!initialized) return;
      const THREE = window.THREE;
      const st = getState();
      const dark = st.dark;
      scene.background = new THREE.Color(dark ? "#0b1220" : "#eef2f6");

      clearGroup(worldGroup);
      clearGroup(wallGroup);
      clearGroup(ceilingGroup);
      clearGroup(conduitGroup);
      clearGroup(deviceGroup);
      devMeshes = [];
      wallPickMeshes = [];

      const W = Math.max(2.0, st.widthM || 5.0);
      const L = Math.max(3.0, st.lengthM || 16.0);
      const H = Math.max(2.6, st.storyHeightM || 3.2);

      const gridSize = Math.ceil(Math.max(W, L) + 8);
      const grid = new THREE.GridHelper(gridSize, gridSize, dark ? 0x334155 : 0x94a3b8, dark ? 0x1e293b : 0xcbd5e1);
      grid.position.y = -0.02;
      worldGroup.add(grid);

      const slabMat = new THREE.MeshStandardMaterial({
        color: dark ? "#162033" : "#e2e8f0",
        roughness: 0.85,
        metalness: 0.05
      });
      const slab = new THREE.Mesh(new THREE.BoxGeometry(W + 0.3, 0.14, L + 0.3), slabMat);
      slab.position.set(0, -0.07, 0);
      worldGroup.add(slab);

      pickFloorMesh = new THREE.Mesh(
        new THREE.PlaneGeometry(W + 1.0, L + 1.0),
        new THREE.MeshBasicMaterial({ visible: false })
      );
      pickFloorMesh.rotation.x = -Math.PI * 0.5;
      pickFloorMesh.position.y = 0.01;
      worldGroup.add(pickFloorMesh);

      (st.rooms || []).forEach(r => {
        const rw = Math.max(0.4, r.x1_m - r.x0_m);
        const rl = Math.max(0.4, r.y1_m - r.y0_m);
        const cx = (r.x0_m + r.x1_m) * 0.5;
        const cy = (r.y0_m + r.y1_m) * 0.5;
        const p3 = to3D(cx, cy, 0.006);

        let roomCol = dark ? "#1e293b" : "#f8fafc";
        if (r.is_wet_zone) roomCol = dark ? "#0e4a5c" : "#bae6fd";
        else if (r.room_type === "stair_hall") roomCol = dark ? "#27273a" : "#e2e8f0";

        const floorTile = new THREE.Mesh(
          new THREE.BoxGeometry(rw - 0.04, 0.012, rl - 0.04),
          new THREE.MeshStandardMaterial({ color: roomCol, roughness: 0.75 })
        );
        floorTile.position.set(p3.x, p3.y, p3.z);
        worldGroup.add(floorTile);

        if (r.room_type === "stair_hall") {
          const nSteps = 10;
          const stepH = (r.ceiling_h_m || H) * 0.45 / nSteps;
          const stepD = (rl * 0.72) / nSteps;
          const stepMat = new THREE.MeshStandardMaterial({ color: dark ? "#475569" : "#94a3b8", roughness: 0.7 });
          for (let k = 0; k < nSteps; k++) {
            const stM = new THREE.Mesh(new THREE.BoxGeometry(rw * 0.62, stepH * (k + 1), stepD * 0.92), stepMat);
            const sy = r.y0_m + rl * 0.14 + stepD * (k + 0.5);
            const sp3 = to3D(cx, sy, stepH * (k + 1) * 0.5);
            stM.position.set(sp3.x, sp3.y, sp3.z);
            worldGroup.add(stM);
          }
        }

        const ceilM = new THREE.Mesh(
          new THREE.PlaneGeometry(rw, rl),
          new THREE.MeshStandardMaterial({
            color: dark ? "#334155" : "#cbd5e1",
            transparent: true,
            opacity: 0.18,
            side: THREE.DoubleSide,
            depthWrite: false
          })
        );
        ceilM.rotation.x = Math.PI * 0.5;
        ceilM.position.set(p3.x, r.ceiling_h_m || H, p3.z);
        ceilingGroup.add(ceilM);
      });
      ceilingGroup.visible = cfg3d.showCeiling;

      const wallOp = cfg3d.xrayOpacity;
      const extWallMat = new THREE.MeshStandardMaterial({
        color: dark ? "#94a3b8" : "#64748b",
        transparent: true,
        opacity: wallOp,
        roughness: 0.6,
        depthWrite: false
      });
      const intWallMat = new THREE.MeshStandardMaterial({
        color: "#fb923c",
        transparent: true,
        opacity: Math.min(0.65, wallOp + 0.08),
        roughness: 0.65,
        depthWrite: false
      });
      const edgeLineMat = new THREE.LineBasicMaterial({
        color: dark ? "#64748b" : "#475569",
        transparent: true,
        opacity: 0.55
      });

      function addWallBox(x0, y0, x1, y1, thickM, heightM, isExt) {
        const len = Math.hypot(x1 - x0, y1 - y0);
        if (len < 0.15) return;
        const pMid = to3D((x0 + x1) * 0.5, (y0 + y1) * 0.5, heightM * 0.5);
        const geom = new THREE.BoxGeometry(len, heightM, thickM);
        const mesh = new THREE.Mesh(geom, isExt ? extWallMat : intWallMat);
        mesh.position.set(pMid.x, pMid.y, pMid.z);
        const ang = Math.atan2(-(y1 - y0), x1 - x0);
        mesh.rotation.y = -ang;
        wallGroup.add(mesh);
        wallPickMeshes.push(mesh);

        const edges = new THREE.LineSegments(new THREE.EdgesGeometry(geom), edgeLineMat);
        edges.position.copy(mesh.position);
        edges.rotation.copy(mesh.rotation);
        wallGroup.add(edges);
      }

      addWallBox(0, 0, W, 0, 0.18, H, true);
      addWallBox(0, L, W, L, 0.18, H, true);
      addWallBox(0, 0, 0, L, 0.18, H, true);
      addWallBox(W, 0, W, L, 0.18, H, true);

      const seenSegs = new Set();
      (st.walls || []).forEach(w => {
        const key = [w.x0_m.toFixed(1), w.y0_m.toFixed(1), w.x1_m.toFixed(1), w.y1_m.toFixed(1)].join(",");
        if (seenSegs.has(key)) return;
        seenSegs.add(key);
        const isExt = (w.thickness_mm || 100) >= 180;
        addWallBox(w.x0_m, w.y0_m, w.x1_m, w.y1_m, isExt ? 0.16 : 0.10, H, isExt);
      });
      (st.rooms || []).forEach(r => {
        const segs = [
          [r.x0_m, r.y0_m, r.x1_m, r.y0_m],
          [r.x0_m, r.y1_m, r.x1_m, r.y1_m],
          [r.x0_m, r.y0_m, r.x0_m, r.y1_m],
          [r.x1_m, r.y0_m, r.x1_m, r.y1_m]
        ];
        segs.forEach(sg => {
          const onOuter = (
            (Math.abs(sg[1]) < 0.05 && Math.abs(sg[3]) < 0.05) ||
            (Math.abs(sg[1] - L) < 0.05 && Math.abs(sg[3] - L) < 0.05) ||
            (Math.abs(sg[0]) < 0.05 && Math.abs(sg[2]) < 0.05) ||
            (Math.abs(sg[0] - W) < 0.05 && Math.abs(sg[2] - W) < 0.05)
          );
          if (onOuter) return;
          const k = sg.map(v => v.toFixed(1)).join(",");
          if (seenSegs.has(k)) return;
          seenSegs.add(k);
          addWallBox(sg[0], sg[1], sg[2], sg[3], 0.09, r.ceiling_h_m || H, false);
        });
      });

      const db = (st.placements || []).find(p => p.symbol === "db_panel");
      const zCeil = Math.max(2.7, H - 0.12);
      if (db && cfg3d.showWires) {
        const dbP = to3D(db.x_m, db.y_m, db.z_m);
        const dbTop = to3D(db.x_m, db.y_m, zCeil);
        addPipeSegment(conduitGroup, dbP, dbTop, 0.022, "#ef4444");

        const spineX = Math.max(0.35, Math.min(W - 0.35, db.x_m + (db.x_m < W * 0.5 ? 0.35 : -0.35)));
        const symMap = getSymMap();
        (st.placements || []).forEach(p => {
          if (p.symbol === "db_panel") return;
          const sp = symMap[p.symbol] || symMap.socket_double;
          const devP = to3D(p.x_m, p.y_m, p.z_m);
          const devTop = to3D(p.x_m, p.y_m, zCeil);
          const spineAtDev = to3D(spineX, p.y_m, zCeil);
          const spineAtDb = to3D(spineX, db.y_m, zCeil);

          let cHex = "#38bdf8";
          if (p.symbol === "light_led" || p.symbol === "light_tube" || p.symbol.startsWith("sw_")) cHex = "#facc15";
          else if (p.symbol === "ac_unit" || p.symbol === "cooker" || p.symbol === "water_heater") cHex = "#fb923c";

          if (sp.mount !== "ceiling") {
            addPipeSegment(conduitGroup, devP, devTop, 0.013, cHex);
          }
          addPipeSegment(conduitGroup, devTop, spineAtDev, 0.011, cHex);
          addPipeSegment(conduitGroup, spineAtDev, spineAtDb, 0.012, cHex);
          addPipeSegment(conduitGroup, spineAtDb, dbTop, 0.014, cHex);
        });
      }
      conduitGroup.visible = cfg3d.showWires;

      (st.placements || []).forEach(item => {
        const m = buildDeviceMesh(item, item.id === st.selectedId);
        deviceGroup.add(m);
        devMeshes.push({ mesh: m, item });
      });
    }

    function raycastFromEvent(evt) {
      const THREE = window.THREE;
      const rect = renderer.domElement.getBoundingClientRect();
      const ndc = new THREE.Vector2(
        ((evt.clientX - rect.left) / rect.width) * 2 - 1,
        -((evt.clientY - rect.top) / rect.height) * 2 + 1
      );
      const rc = new THREE.Raycaster();
      rc.setFromCamera(ndc, camera);
      return rc;
    }

    function bindEvents() {
      const dom = renderer.domElement;
      dom.addEventListener("contextmenu", e => e.preventDefault());

      dom.addEventListener("wheel", e => {
        e.preventDefault();
        orbit.radius *= (e.deltaY < 0 ? 0.90 : 1.11);
        updateCamera();
      }, { passive: false });

      dom.addEventListener("mousedown", e => {
        const THREE = window.THREE;
        const st = getState();
        const symMap = getSymMap();
        pointer.down = true;
        pointer.btn = e.button;
        pointer.startX = e.clientX;
        pointer.startY = e.clientY;
        pointer.moved = false;
        pointer.dragItem = null;

        if (e.button === 2 || e.button === 1 || (e.button === 0 && e.altKey)) {
          pointer.mode = "pan";
          dom.style.cursor = "grabbing";
          return;
        }
        if (e.button !== 0) return;

        const rc = raycastFromEvent(e);

        if (symMap[st.tool]) {
          const hitsW = rc.intersectObjects(wallPickMeshes, false);
          const hitsF = pickFloorMesh ? rc.intersectObject(pickFloorMesh, false) : [];
          const hit = (hitsW.length > 0 && hitsW[0].point.y >= 0.05) ? hitsW[0] : (hitsF.length > 0 ? hitsF[0] : null);
          if (hit) {
            const pt2 = from3D(hit.point.x, hit.point.z);
            const zClick = (hitsW.length > 0 && hit === hitsW[0]) ? Math.max(0.25, Math.min((st.storyHeightM || 3.1) - 0.2, hit.point.y)) : null;
            onPlaceAt(pt2.x_m, pt2.y_m, zClick);
            pointer.down = false;
            return;
          }
        }

        const hitsDev = rc.intersectObjects(deviceGroup.children, true);
        if (hitsDev.length > 0) {
          const devId = hitsDev[0].object.userData.deviceId;
          const found = (st.placements || []).find(p => p.id === devId);
          if (found) {
            onSelect(devId);
            pointer.dragItem = found;
            pointer.dragStartZ = found.z_m;
            const sp = symMap[found.symbol] || symMap.socket_double;
            const wantZ = (cfg3d.dragZMode || e.shiftKey) && sp.mount !== "ceiling";
            if (wantZ) {
              pointer.mode = "drag_z";
              dom.style.cursor = "ns-resize";
            } else {
              pointer.mode = "drag_xy";
              pointer.dragPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), -found.z_m);
              dom.style.cursor = "move";
            }
            return;
          }
        }

        pointer.mode = "orbit";
        dom.style.cursor = "grabbing";
      });

      window.addEventListener("mousemove", e => {
        if (!active || !pointer.down) return;
        const THREE = window.THREE;
        const dx = e.clientX - pointer.startX;
        const dy = e.clientY - pointer.startY;
        if (Math.hypot(dx, dy) > 3) pointer.moved = true;

        if (pointer.mode === "orbit") {
          orbit.theta -= dx * 0.008;
          orbit.phi -= dy * 0.007;
          pointer.startX = e.clientX;
          pointer.startY = e.clientY;
          updateCamera();
          return;
        }
        if (pointer.mode === "pan") {
          const scale = orbit.radius * 0.0018;
          const right = new THREE.Vector3(Math.cos(orbit.theta), 0, -Math.sin(orbit.theta));
          const fwd = new THREE.Vector3(-Math.sin(orbit.theta), 0, -Math.cos(orbit.theta));
          orbit.target.x -= (right.x * dx - fwd.x * dy) * scale;
          orbit.target.z -= (right.z * dx - fwd.z * dy) * scale;
          pointer.startX = e.clientX;
          pointer.startY = e.clientY;
          updateCamera();
          return;
        }
        if (pointer.mode === "drag_z" && pointer.dragItem) {
          const st = getState();
          const maxZ = Math.max(2.4, (st.storyHeightM || 3.1) - 0.15);
          const nextZ = Math.max(0.15, Math.min(maxZ, pointer.dragStartZ - dy * 0.012));
          pointer.dragItem.z_m = Math.round(nextZ * 20) / 20;
          onMutate(false);
          rebuildScene();
          return;
        }
        if (pointer.mode === "drag_xy" && pointer.dragItem && pointer.dragPlane) {
          const rc = raycastFromEvent(e);
          const hitPt = new THREE.Vector3();
          if (rc.ray.intersectPlane(pointer.dragPlane, hitPt)) {
            const p2 = from3D(hitPt.x, hitPt.z);
            snapToRoomWall(pointer.dragItem, p2.x_m, p2.y_m);
            onMutate(false);
            rebuildScene();
          }
        }
      });

      window.addEventListener("mouseup", () => {
        if (!active) return;
        if (pointer.mode === "orbit" && !pointer.moved) {
          onSelect(null);
        }
        pointer.down = false;
        pointer.mode = "none";
        pointer.dragItem = null;
        if (renderer && renderer.domElement) {
          const st = getState();
          renderer.domElement.style.cursor = getSymMap()[st.tool] ? "crosshair" : "grab";
        }
      });
    }

    function ensureInit() {
      if (initialized) return true;
      if (!window.THREE) {
        container.innerHTML = `<div style="padding:24px;color:#fbbf24;font-size:13px;">⚠️ Đang tải thư viện Three.js WebGL... Nếu mạng nội bộ không có Internet, vui lòng dùng chế độ Mặt bằng 2D và Mặt cắt Tường 2D.</div>`;
        return false;
      }
      const THREE = window.THREE;
      container.innerHTML = "";
      scene = new THREE.Scene();
      const w = Math.max(320, container.clientWidth || 780);
      const h = Math.max(320, container.clientHeight || 600);
      camera = new THREE.PerspectiveCamera(42, w / h, 0.1, 160);
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      renderer.setSize(w, h);
      container.appendChild(renderer.domElement);

      const amb = new THREE.AmbientLight(0xffffff, 0.72);
      const dir1 = new THREE.DirectionalLight(0xffffff, 0.75);
      dir1.position.set(8, 16, 10);
      const dir2 = new THREE.DirectionalLight(0x93c5fd, 0.35);
      dir2.position.set(-10, 9, -8);
      scene.add(amb, dir1, dir2);

      worldGroup = new THREE.Group();
      wallGroup = new THREE.Group();
      ceilingGroup = new THREE.Group();
      conduitGroup = new THREE.Group();
      deviceGroup = new THREE.Group();
      scene.add(worldGroup, wallGroup, ceilingGroup, conduitGroup, deviceGroup);

      bindEvents();
      initialized = true;
      setPresetView("iso");
      rebuildScene();

      const loop = () => {
        animId = requestAnimationFrame(loop);
        if (active && renderer && scene && camera) {
          renderer.render(scene, camera);
        }
      };
      loop();
      return true;
    }

    function resize() {
      if (!initialized || !renderer || !camera) return;
      const w = Math.max(300, container.clientWidth || 780);
      const h = Math.max(300, container.clientHeight || 600);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    }

    return {
      activate() {
        active = true;
        if (ensureInit()) {
          resize();
          rebuildScene();
        }
      },
      deactivate() {
        active = false;
      },
      refresh() {
        if (initialized) rebuildScene();
      },
      resize,
      setPresetView,
      setConfig(partial) {
        Object.assign(cfg3d, partial || {});
        if (initialized) rebuildScene();
      },
      zoom(factor) {
        orbit.radius *= factor;
        updateCamera();
      }
    };
  }

  window.createCad3DEngine = createCad3DEngine;
})();
