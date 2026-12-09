(function() {
  "use strict";

  function createCad3DEngine(opts) {
    const container = opts.container;
    const getState = opts.getState;
    const getSymMap = opts.getSymMap;
    const getBranches = opts.getBranches;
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
    let structGroup = null;
    let wallGroup = null;
    let ceilingGroup = null;
    let conduitGroup = null;
    let deviceGroup = null;
    let guideGroup = null;
    let pickFloorMesh = null;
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
      xrayOpacity: 0.26,
      showCeiling: false,
      showStructure: true,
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
      const phi = Math.max(0.10, Math.min(Math.PI * 0.49, orbit.phi));
      const r = Math.max(2.2, Math.min(65.0, orbit.radius));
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

    function resetView() {
      const st = getState();
      const diag = Math.hypot(st.widthM, st.lengthM);
      orbit.target = { x: 0, y: Math.min(1.5, (st.storyHeightM || 3.2) * 0.40), z: 0 };
      orbit.theta = 0.72;
      orbit.phi = 0.94;
      orbit.radius = Math.max(9.5, diag * 1.05);
      updateCamera();
    }

    function setTopView() {
      const st = getState();
      const diag = Math.hypot(st.widthM, st.lengthM);
      orbit.target = { x: 0, y: 0.6, z: 0 };
      orbit.theta = 0.001;
      orbit.phi = 0.12;
      orbit.radius = Math.max(10.0, diag * 1.15);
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
        roughness: 0.35,
        metalness: 0.18,
        emissive: colorHex,
        emissiveIntensity: 0.18
      });
      const mesh = new THREE.Mesh(geom, mat);
      mesh.position.copy(v1).add(v2).multiplyScalar(0.5);
      mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), v2.clone().sub(v1).normalize());
      parent.add(mesh);
    }

    function addGuideLine(parent, p1, p2, colorHex) {
      const THREE = window.THREE;
      const geom = new THREE.BufferGeometry().setFromPoints([
        new THREE.Vector3(p1.x, p1.y, p1.z),
        new THREE.Vector3(p2.x, p2.y, p2.z)
      ]);
      const mat = new THREE.LineBasicMaterial({ color: colorHex });
      parent.add(new THREE.Line(geom, mat));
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
        emissiveIntensity: isSelected ? 0.58 : 0.18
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
          const box = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.56, 0.14), baseMat);
          const door = new THREE.Mesh(new THREE.BoxGeometry(0.40, 0.48, 0.03), new THREE.MeshStandardMaterial({ color: "#1e293b", roughness: 0.4 }));
          door.position.z = 0.07;
          g.add(box, door);
          // Thanh DIN với các tép CB màu minh họa trực tiếp trên Tủ DB
          const cbColors = ["#ef4444", "#facc15", "#38bdf8", "#f87171", "#a78bfa", "#fb923c"];
          cbColors.forEach((cc, idx) => {
            const cbM = new THREE.Mesh(
              new THREE.BoxGeometry(0.045, 0.11, 0.04),
              new THREE.MeshStandardMaterial({ color: cc, emissive: cc, emissiveIntensity: 0.25 })
            );
            cbM.position.set(-0.14 + idx * 0.056, 0.04, 0.095);
            g.add(cbM);
          });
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
          new THREE.TorusGeometry(0.34, 0.024, 10, 28),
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
      clearGroup(structGroup);
      clearGroup(wallGroup);
      clearGroup(ceilingGroup);
      clearGroup(conduitGroup);
      clearGroup(deviceGroup);
      clearGroup(guideGroup);
      wallPickMeshes = [];

      const W = Math.max(2.0, st.widthM || 5.0);
      const L = Math.max(3.0, st.lengthM || 16.0);
      const H = Math.max(2.6, st.storyHeightM || 3.2);

      // Lưới mặt đất & Trục gốc O(0,0) tại giao Trục 1–A (Góc trái mặt tiền)
      const gridSize = Math.ceil(Math.max(W, L) + 8);
      const grid = new THREE.GridHelper(gridSize, gridSize, dark ? 0x334155 : 0x94a3b8, dark ? 0x1e293b : 0xcbd5e1);
      grid.position.y = -0.14;
      worldGroup.add(grid);

      const oP = to3D(0, 0, 0.04);
      const oBall = new THREE.Mesh(
        new THREE.SphereGeometry(0.10, 14, 14),
        new THREE.MeshBasicMaterial({ color: "#fbbf24" })
      );
      oBall.position.set(oP.x, oP.y, oP.z);
      worldGroup.add(oBall);
      addPipeSegment(worldGroup, oP, to3D(1.5, 0, 0.04), 0.025, "#ef4444"); // +X đỏ (từ Trục 1 sang phải)
      addPipeSegment(worldGroup, oP, to3D(0, 1.8, 0.04), 0.025, "#22c55e"); // +Y xanh lá (từ Mặt tiền Trục A vào sâu)
      addPipeSegment(worldGroup, oP, to3D(0, 0, 1.4), 0.022, "#38bdf8");   // +Z xanh dương (lên trên)

      pickFloorMesh = new THREE.Mesh(
        new THREE.PlaneGeometry(W + 6.0, L + 6.0),
        new THREE.MeshBasicMaterial({ visible: false })
      );
      pickFloorMesh.rotation.x = -Math.PI * 0.5;
      pickFloorMesh.position.y = 0.01;
      worldGroup.add(pickFloorMesh);

      // 1. HÌNH HỌC KẾT CẤU THẬT ĐỒNG BỘ 1-1 TỪ SƠ BỘ TOÀN NHÀ (Ô SÀN TRỪ Ô TRỐNG, BAN CÔNG, CỘT, DẦM)
      const sg = st.structStory || {};
      const realSlabs = Array.isArray(sg.slabs) ? sg.slabs : [];
      const realCols = Array.isArray(sg.columns) ? sg.columns : [];
      const realBeams = Array.isArray(sg.beams) ? sg.beams : [];

      if (realSlabs.length > 0) {
        realSlabs.forEach(sl => {
          const sw = Math.max(0.15, sl.x1 - sl.x0);
          const sLen = Math.max(0.15, sl.y1 - sl.y0);
          const sth = Math.max(0.08, sl.thick || 0.12);
          const p3 = to3D((sl.x0 + sl.x1) * 0.5, (sl.y0 + sl.y1) * 0.5, -sth * 0.5);
          const slCol = sl.kind === "balcony" ? (dark ? "#0e4a5c" : "#bae6fd") : (dark ? "#162236" : "#cbd5e1");
          const mesh = new THREE.Mesh(
            new THREE.BoxGeometry(sw, sth, sLen),
            new THREE.MeshStandardMaterial({ color: slCol, roughness: 0.85, metalness: 0.05 })
          );
          mesh.position.set(p3.x, p3.y, p3.z);
          worldGroup.add(mesh);
        });
      } else {
        const slab = new THREE.Mesh(
          new THREE.BoxGeometry(W + 0.25, 0.12, L + 0.25),
          new THREE.MeshStandardMaterial({ color: dark ? "#162033" : "#cbd5e1", roughness: 0.85 })
        );
        slab.position.set(0, -0.06, 0);
        worldGroup.add(slab);
      }

      // Cột BTCT & Dầm khung đỉnh tầng từ Sơ bộ toàn nhà
      const colMat = new THREE.MeshStandardMaterial({ color: dark ? "#64748b" : "#94a3b8", roughness: 0.6 });
      const beamMat = new THREE.MeshStandardMaterial({
        color: dark ? "#475569" : "#94a3b8",
        transparent: true,
        opacity: Math.min(0.42, cfg3d.xrayOpacity + 0.12),
        depthWrite: false
      });
      const structEdgeMat = new THREE.LineBasicMaterial({ color: dark ? "#94a3b8" : "#475569", transparent: true, opacity: 0.5 });

      realCols.forEach(c => {
        const cw = Math.max(0.14, c.x1 - c.x0);
        const cl = Math.max(0.14, c.y1 - c.y0);
        const ch = Math.max(0.5, c.z1 - c.z0);
        const p3 = to3D((c.x0 + c.x1) * 0.5, (c.y0 + c.y1) * 0.5, (c.z0 + c.z1) * 0.5);
        const geo = new THREE.BoxGeometry(cw, ch, cl);
        const mesh = new THREE.Mesh(geo, colMat);
        mesh.position.set(p3.x, p3.y, p3.z);
        structGroup.add(mesh);
        const ed = new THREE.LineSegments(new THREE.EdgesGeometry(geo), structEdgeMat);
        ed.position.copy(mesh.position);
        structGroup.add(ed);
      });
      realBeams.forEach(b => {
        const bw = Math.max(0.12, b.x1 - b.x0);
        const bl = Math.max(0.12, b.y1 - b.y0);
        const bh = Math.max(0.18, b.z1 - b.z0);
        const p3 = to3D((b.x0 + b.x1) * 0.5, (b.y0 + b.y1) * 0.5, (b.z0 + b.z1) * 0.5);
        const geo = new THREE.BoxGeometry(bw, bh, bl);
        const mesh = new THREE.Mesh(geo, beamMat);
        mesh.position.set(p3.x, p3.y, p3.z);
        structGroup.add(mesh);
      });
      structGroup.visible = cfg3d.showStructure;

      // 2. Lớp lát sàn từng phòng & bậc cầu thang 3D
      (st.rooms || []).forEach(r => {
        const rw = Math.max(0.4, r.x1_m - r.x0_m);
        const rl = Math.max(0.4, r.y1_m - r.y0_m);
        const cx = (r.x0_m + r.x1_m) * 0.5;
        const cy = (r.y0_m + r.y1_m) * 0.5;
        const p3 = to3D(cx, cy, 0.008);

        let roomCol = dark ? "#1e293b" : "#f8fafc";
        if (r.room_type === "balcony") roomCol = dark ? "#123e54" : "#bae6fd";
        else if (r.is_wet_zone) roomCol = dark ? "#0e4a5c" : "#cffafe";
        else if (r.room_type === "stair_hall") roomCol = dark ? "#2a273f" : "#e2e8f0";

        const floorTile = new THREE.Mesh(
          new THREE.BoxGeometry(rw - 0.04, 0.014, rl - 0.04),
          new THREE.MeshStandardMaterial({ color: roomCol, roughness: 0.78 })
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

      // 3. Tường thật từ Sơ bộ toàn nhà (X-Ray)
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
        opacity: 0.52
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

      const seenSegs = new Set();
      (st.walls || []).forEach(w => {
        const key = [w.x0_m.toFixed(1), w.y0_m.toFixed(1), w.x1_m.toFixed(1), w.y1_m.toFixed(1)].join(",");
        if (seenSegs.has(key)) return;
        seenSegs.add(key);
        const isExt = (w.thickness_mm || 100) >= 180;
        const hWall = Math.max(1.1, (st.storyHeightM || H) - 0.30);
        addWallBox(w.x0_m, w.y0_m, w.x1_m, w.y1_m, isExt ? 0.18 : 0.10, hWall, isExt);
      });
      if (seenSegs.size === 0) {
        addWallBox(0, 0, W, 0, 0.18, H, true);
        addWallBox(0, L, W, L, 0.18, H, true);
        addWallBox(0, 0, 0, L, 0.18, H, true);
        addWallBox(W, 0, W, L, 0.18, H, true);
      }

      // 4. Tuyến ống nhánh 3D chính xác xuất phát từ từng CB (tách riêng Chiếu sáng / Ổ cắm / Điều hòa / Tải riêng)
      if (cfg3d.showWires) {
        const branches = getBranches();
        branches.forEach(br => {
          const pts = br.pts_local || [];
          const rad = br.radius_m || 0.013;
          for (let i = 0; i < pts.length - 1; i++) {
            const a = to3D(pts[i][0], pts[i][1], pts[i][2]);
            const b = to3D(pts[i + 1][0], pts[i + 1][1], pts[i + 1][2]);
            addPipeSegment(conduitGroup, a, b, rad, br.color || "#38bdf8");
          }
        });
      }
      conduitGroup.visible = cfg3d.showWires;

      // 5. Các thiết bị 3D + đường gióng tọa độ X, Y, Z từ gốc O(0,0) cho thiết bị đang chọn
      (st.placements || []).forEach(item => {
        const isSel = (item.id === st.selectedId);
        const m = buildDeviceMesh(item, isSel);
        deviceGroup.add(m);
        if (isSel) {
          // Đường gióng X (đỏ: từ Trục 1 x=0 -> item.x_m), Y (xanh lá: từ Trục A y=0 -> item.y_m), Z (xanh dương: từ sàn -> item.z_m)
          addGuideLine(guideGroup, to3D(0, item.y_m, 0.05), to3D(item.x_m, item.y_m, 0.05), "#ef4444");
          addGuideLine(guideGroup, to3D(item.x_m, 0, 0.05), to3D(item.x_m, item.y_m, 0.05), "#22c55e");
          addGuideLine(guideGroup, to3D(item.x_m, item.y_m, 0.05), to3D(item.x_m, item.y_m, item.z_m), "#38bdf8");
        }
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
      structGroup = new THREE.Group();
      wallGroup = new THREE.Group();
      ceilingGroup = new THREE.Group();
      conduitGroup = new THREE.Group();
      deviceGroup = new THREE.Group();
      guideGroup = new THREE.Group();
      scene.add(worldGroup, structGroup, wallGroup, ceilingGroup, conduitGroup, deviceGroup, guideGroup);

      bindEvents();
      initialized = true;
      resetView();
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
      resetView,
      setTopView,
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
