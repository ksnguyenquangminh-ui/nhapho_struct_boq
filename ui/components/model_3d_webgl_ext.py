"""Phần mở rộng Frontend Three.js WebGL Đợt 109B: Tường 3D SSOT, Cô lập tầng, Mặt cắt động & Physical/Analytical."""

from __future__ import annotations

MODEL_3D_EXT_CSS = r"""
  .wrap.controls-bottom #ext3dBar { order: 4; }
  .wrap.controls-bottom #modeBar { order: 5; }
  .wrap.controls-bottom .top-bar { order: 6; }
  .wrap.controls-bottom #infoPanel { order: 7; }
  .ext3d-bar {
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
    gap: 8px; padding: 6px 12px; background: __CARD_BG__; border-bottom: 1px solid __BORDER__;
    font-size: 12px;
  }
  .ext3d-grp { display: inline-flex; align-items: center; gap: 6px; flex-wrap: wrap; }
  .ext3d-grp label { display: inline-flex; align-items: center; gap: 4px; color: __FG__; cursor: pointer; user-select: none; }
  .ext3d-bar select { max-width: 220px; width: auto; padding: 3px 7px; font-size: 11.8px; }
  .ext3d-bar input[type="range"] { width: 115px; accent-color: __ACCENT__; cursor: pointer; }
  .ext3d-val { min-width: 54px; font-weight: 700; color: __ACCENT__; font-variant-numeric: tabular-nums; }
  .vmode-btn { padding: 3px 8px; border-radius: 6px; border: 1px solid __BORDER__; background: transparent; color: __FG__; font-size: 11.8px; font-weight: 600; cursor: pointer; }
  .vmode-btn.active { background: __ACCENT__; color: #ffffff; border-color: __ACCENT__; }
"""

MODEL_3D_EXT_BAR_HTML = r"""  <div id="ext3dBar" class="ext3d-bar">
    <div class="ext3d-grp" title="Chuyển nhanh giữa mô hình khối vật lý 3D, chế độ kết hợp trong suốt và sơ đồ tính tim thanh FEM">
      <button type="button" id="btnViewPhysical" class="vmode-btn active" data-vmode="physical">🧊 Vật lý 3D</button>
      <button type="button" id="btnViewHybrid" class="vmode-btn" data-vmode="hybrid">🔀 Kết hợp</button>
      <button type="button" id="btnViewAnalytical" class="vmode-btn" data-vmode="analytical">📐 Sơ đồ tính FEM</button>
    </div>
    <div class="ext3d-grp" title="Cô lập riêng từng tầng hoặc cắt tích lũy từ móng lên tầng đang chọn">
      <select id="selStoryIso"><option value="ALL">🏢 Tất cả các tầng</option></select>
      <label><input type="checkbox" id="chkStoryBelow" checked />Từ móng lên</label>
    </div>
    <div class="ext3d-grp" title="Mặt cắt động 3D (Section Plane) theo phương Z, Y hoặc X để soi cổ cột, hố thang và giao cắt bên trong">
      <select id="selSectionAxis">
        <option value="OFF">✂️ Không cắt mặt phẳng</option>
        <option value="Z">✂️ Cắt ngang Z (Cao độ)</option>
        <option value="Y">✂️ Cắt dọc Y (Chiều sâu)</option>
        <option value="X">✂️ Cắt ngang X (Bề rộng)</option>
      </select>
      <input type="range" id="rngSectionCut" min="0" max="100" value="100" disabled />
      <span id="lblSectionVal" class="ext3d-val">—</span>
      <button type="button" id="btnSectionFlip" disabled title="Đảo chiều giữ phần bên kia mặt phẳng cắt">⇄</button>
    </div>
  </div>"""

MODEL_3D_EXT_JS = r"""
    // === ĐỢT 109B: TƯỜNG 3D SSOT, CÔ LẬP TẦNG, MẶT CẮT ĐỘNG & PHYSICAL / ANALYTICAL 3D ===
    const UNIFIED_3D = SCENE_META.unified_3d || {};
    const U3D_WALLS = Array.isArray(UNIFIED_3D.walls) ? UNIFIED_3D.walls : [];
    const U3D_STORIES = Array.isArray(UNIFIED_3D.stories_meta) ? UNIFIED_3D.stories_meta : [];
    const U3D_ANA = UNIFIED_3D.analytical_3d || { nodes: [], members: [] };
    const U3D_BOUNDS = UNIFIED_3D.bounds || { x_min: 0, y_min: 0, z_min: minZ, x_max: maxX, y_max: maxY, z_max: maxZ };

    renderer.localClippingEnabled = true;
    const activeClipPlanes = [];
    let currentViewMode = 'physical';
    const hybridMatCache = {};
    const anaObjects = [];

    function getHybridMatFor(mesh) {
      const baseM = getMeshDisplayMat(mesh);
      const hex = (baseM && baseM.color) ? baseM.color.getHex() : 0x64748B;
      if (!hybridMatCache[hex]) {
        hybridMatCache[hex] = new THREE.MeshLambertMaterial({
          color: hex,
          transparent: true,
          opacity: 0.20,
          depthWrite: false,
          side: THREE.DoubleSide,
          clippingPlanes: activeClipPlanes
        });
      }
      return hybridMatCache[hex];
    }

    // 1. Dựng khối Tường 3D (Tầng 1 trên Đà kiềng, tầng trên & vách ngăn) từ SSOT unified_3d.walls
    const wallBeamMat = new THREE.MeshLambertMaterial({
      color: DARK_BG ? 0xE07A5F : 0xC2410C,
      transparent: true,
      opacity: 0.36,
      depthWrite: false,
      side: THREE.DoubleSide
    });
    const wallPartMat = new THREE.MeshLambertMaterial({
      color: DARK_BG ? 0xF4A261 : 0xEA580C,
      transparent: true,
      opacity: 0.32,
      depthWrite: false,
      side: THREE.DoubleSide
    });
    const wallEdgeMat = new THREE.LineBasicMaterial({
      color: DARK_BG ? 0xFDBA74 : 0x9A3412,
      transparent: true,
      opacity: 0.48
    });

    function buildUnifiedWalls3d() {
      U3D_WALLS.forEach(w => {
        if (!w || !w.bbox || w.bbox.length !== 6) return;
        const bb = w.bbox;
        const dz = bb[5] - bb[2];
        const lenM = Math.max(0.02, Number(w.length_m || 0) || Math.hypot(bb[3] - bb[0], bb[4] - bb[1]));
        const thkM = Math.max(0.05, Number(w.thickness_mm || 100) / 1000.0);
        if (dz <= 1e-4) return;
        BY_UID[w.uid] = w;
        const wMat = (w.wall_kind === 'partition_wall') ? wallPartMat : wallBeamMat;
        const mesh = new THREE.Mesh(unitBoxGeo, wMat);
        mesh.position.set(w.cx, 0.5 * (bb[2] + bb[5]), -w.cy);
        mesh.scale.set(lenM, dz, thkM);
        mesh.rotation.y = Number(w.angle_rad || 0);
        const sIdx = (w.story_index != null) ? Number(w.story_index) : 0;
        mesh.userData = {
          uid: w.uid,
          group: 'wall',
          story_index: sIdx,
          baseMat: wMat,
          statusMat: statusMats.NONE_slab
        };
        layerGroups.wall.add(mesh);
        pickableMeshes.push(mesh);

        const ln = new THREE.LineSegments(unitEdgeGeo, wallEdgeMat);
        ln.position.copy(mesh.position);
        ln.scale.copy(mesh.scale);
        ln.rotation.copy(mesh.rotation);
        ln.userData = { uid: w.uid, group: 'wall', story_index: sIdx };
        layerGroups.wall.add(ln);
        edgeLines.push(ln);

        const opt = document.createElement('option');
        opt.value = w.uid;
        opt.textContent = '[Tường] ' + (w.name || w.uid);
        sel.appendChild(opt);
      });
    }
    buildUnifiedWalls3d();

    // 2. Dựng Sơ đồ tính Analytical 3D (đường tim thanh màu theo cấu kiện + nút khung)
    const anaKindColors = {
      col: DARK_BG ? 0x38BDF8 : 0x0284C7,
      neck: DARK_BG ? 0xFB7185 : 0xE11D48,
      beam_main: DARK_BG ? 0xFACC15 : 0xCA8A04,
      beam_secondary: DARK_BG ? 0x2DD4BF : 0x0D9488,
      beam_console: DARK_BG ? 0xFB923C : 0xEA580C,
      beam_edge: DARK_BG ? 0xE879F9 : 0xC026D3,
      plinth: DARK_BG ? 0xA3E635 : 0x4D7C0F,
      tie: DARK_BG ? 0xF97316 : 0xC2410C
    };
    const anaLineMats = {};
    Object.keys(anaKindColors).forEach(k => {
      anaLineMats[k] = new THREE.LineBasicMaterial({ color: anaKindColors[k] });
    });
    const anaNodeGeo = new THREE.SphereGeometry(0.068, 8, 8);
    const anaSupGeo = new THREE.ConeGeometry(0.14, 0.22, 4);
    const anaNodeMats = {
      support: new THREE.MeshBasicMaterial({ color: 0xEF4444 }),
      base: new THREE.MeshBasicMaterial({ color: 0xF59E0B }),
      joint: new THREE.MeshBasicMaterial({ color: DARK_BG ? 0xF8FAFC : 0x0F172A })
    };

    function buildAnalytical3d() {
      (U3D_ANA.members || []).forEach(m => {
        if (!m || !m.p0 || !m.p1) return;
        const p0 = toT(m.p0[0], m.p0[1], m.p0[2]);
        const p1 = toT(m.p1[0], m.p1[1], m.p1[2]);
        const geo = new THREE.BufferGeometry().setFromPoints([p0, p1]);
        const mat = anaLineMats[m.kind] || anaLineMats.beam_main;
        const line = new THREE.Line(geo, mat);
        line.userData = { story_index: (m.story_index != null ? Number(m.story_index) : 0), uid: m.uid || '', kind: m.kind };
        layerGroups.analytical.add(line);
        anaObjects.push(line);
      });
      (U3D_ANA.nodes || []).forEach(nd => {
        if (!nd) return;
        const isSup = (nd.kind === 'support');
        const mesh = new THREE.Mesh(isSup ? anaSupGeo : anaNodeGeo, anaNodeMats[nd.kind] || anaNodeMats.joint);
        const pos = toT(nd.x, nd.y, nd.z);
        mesh.position.copy(pos);
        if (isSup) mesh.position.y -= 0.11;
        mesh.userData = { story_index: (nd.story_index != null ? Number(nd.story_index) : 0), node_id: nd.id };
        layerGroups.analytical.add(mesh);
        anaObjects.push(mesh);
      });
      layerGroups.analytical.visible = false;
    }
    buildAnalytical3d();

    // 3. Mặt phẳng cắt động (Section Plane X / Y / Z) & Khung chỉ báo vị trí cắt
    const secHelperGrp = new THREE.Group();
    const secPlaneMesh = new THREE.Mesh(
      new THREE.PlaneGeometry(1, 1),
      new THREE.MeshBasicMaterial({ color: 0x38BDF8, transparent: true, opacity: 0.12, side: THREE.DoubleSide, depthWrite: false })
    );
    const secBorderLines = new THREE.LineSegments(
      new THREE.EdgesGeometry(new THREE.PlaneGeometry(1, 1)),
      new THREE.LineBasicMaterial({ color: 0x38BDF8, transparent: true, opacity: 0.78 })
    );
    secHelperGrp.add(secPlaneMesh, secBorderLines);
    secHelperGrp.visible = false;
    scene.add(secHelperGrp);

    const clippableGroups = ['col', 'neck', 'beam', 'tie', 'plinth', 'slab1', 'slab', 'balcony', 'stair', 'fnd', 'wall', 'fem_links', 'analytical'];
    function syncClippingPlanes() {
      const applyMat = mat => {
        if (!mat) return;
        if (Array.isArray(mat)) { mat.forEach(applyMat); return; }
        mat.clippingPlanes = activeClipPlanes;
        mat.clipShadows = true;
      };
      Object.values(mats).forEach(applyMat);
      Object.values(statusMats).forEach(applyMat);
      Object.values(hybridMatCache).forEach(applyMat);
      Object.values(anaLineMats).forEach(applyMat);
      Object.values(anaNodeMats).forEach(applyMat);
      applyMat(edgeMat);
      applyMat(wallBeamMat);
      applyMat(wallPartMat);
      applyMat(wallEdgeMat);
      clippableGroups.forEach(gk => {
        if (layerGroups[gk]) {
          layerGroups[gk].traverse(obj => { if (obj.material) applyMat(obj.material); });
        }
      });
      rebarXrayGroup.traverse(obj => { if (obj.material) applyMat(obj.material); });
    }

    window.__isClipped3d = function(pt) {
      if (!activeClipPlanes.length || !pt) return false;
      for (let i = 0; i < activeClipPlanes.length; i++) {
        if (activeClipPlanes[i].distanceToPoint(pt) < -1e-4) return true;
      }
      return false;
    };

    const selSectionAxis = document.getElementById('selSectionAxis');
    const rngSectionCut = document.getElementById('rngSectionCut');
    const lblSectionVal = document.getElementById('lblSectionVal');
    const btnSectionFlip = document.getElementById('btnSectionFlip');
    let sectionFlipSign = 1;

    function updateSectionPlane() {
      const ax = selSectionAxis ? selSectionAxis.value : 'OFF';
      activeClipPlanes.length = 0;
      if (ax === 'OFF') {
        if (rngSectionCut) rngSectionCut.disabled = true;
        if (btnSectionFlip) btnSectionFlip.disabled = true;
        if (lblSectionVal) lblSectionVal.textContent = '—';
        secHelperGrp.visible = false;
        syncClippingPlanes();
        requestRender();
        return;
      }
      if (rngSectionCut) rngSectionCut.disabled = false;
      if (btnSectionFlip) btnSectionFlip.disabled = false;
      const frac = Number(rngSectionCut.value || 100) / 100.0;
      const pad = 0.25;
      const bx0 = Number(U3D_BOUNDS.x_min) - pad, bx1 = Number(U3D_BOUNDS.x_max) + pad;
      const by0 = Number(U3D_BOUNDS.y_min) - pad, by1 = Number(U3D_BOUNDS.y_max) + pad;
      const bz0 = Number(U3D_BOUNDS.z_min) - pad, bz1 = Number(U3D_BOUNDS.z_max) + pad;
      const spanX = Math.max(1.0, bx1 - bx0), spanY = Math.max(1.0, by1 - by0), spanZ = Math.max(1.0, bz1 - bz0);
      const midX = 0.5 * (bx0 + bx1), midY = 0.5 * (by0 + by1), midZ = 0.5 * (bz0 + bz1);

      let cutVal = 0;
      let plane;
      secHelperGrp.rotation.set(0, 0, 0);
      if (ax === 'Z') {
        cutVal = bz0 + frac * spanZ;
        plane = new THREE.Plane(new THREE.Vector3(0, -sectionFlipSign, 0), sectionFlipSign * cutVal);
        secHelperGrp.position.set(midX, cutVal, -midY);
        secHelperGrp.rotation.x = -Math.PI * 0.5;
        secHelperGrp.scale.set(spanX + 0.6, spanY + 0.6, 1);
      } else if (ax === 'Y') {
        cutVal = by0 + frac * spanY;
        plane = new THREE.Plane(new THREE.Vector3(0, 0, sectionFlipSign), sectionFlipSign * cutVal);
        secHelperGrp.position.set(midX, midZ, -cutVal);
        secHelperGrp.scale.set(spanX + 0.6, spanZ + 0.6, 1);
      } else {
        cutVal = bx0 + frac * spanX;
        plane = new THREE.Plane(new THREE.Vector3(-sectionFlipSign, 0, 0), sectionFlipSign * cutVal);
        secHelperGrp.position.set(cutVal, midZ, -midY);
        secHelperGrp.rotation.y = Math.PI * 0.5;
        secHelperGrp.scale.set(spanY + 0.6, spanZ + 0.6, 1);
      }
      activeClipPlanes.push(plane);
      secHelperGrp.visible = true;
      if (lblSectionVal) {
        const sgn = (cutVal >= 0 && ax === 'Z') ? '+' : '';
        lblSectionVal.textContent = ax + '=' + sgn + cutVal.toFixed(2) + 'm';
      }
      syncClippingPlanes();
      requestRender();
    }

    if (selSectionAxis) {
      selSectionAxis.addEventListener('change', () => {
        sectionFlipSign = 1;
        if (rngSectionCut) rngSectionCut.value = (selSectionAxis.value === 'Z') ? '65' : '55';
        updateSectionPlane();
      });
    }
    if (rngSectionCut) rngSectionCut.addEventListener('input', updateSectionPlane);
    if (btnSectionFlip) {
      btnSectionFlip.addEventListener('click', () => {
        sectionFlipSign = -sectionFlipSign;
        updateSectionPlane();
      });
    }

    // 4. Cô lập tầng (Story Isolation) dựa trên stories_meta & story_index
    const selStoryIso = document.getElementById('selStoryIso');
    const chkStoryBelow = document.getElementById('chkStoryBelow');
    if (selStoryIso && U3D_STORIES.length) {
      U3D_STORIES.forEach(st => {
        const opt = document.createElement('option');
        opt.value = String(st.story_index);
        opt.textContent = st.label;
        selStoryIso.appendChild(opt);
      });
    }

    function isStoryMatch(sIdx) {
      if (!selStoryIso || selStoryIso.value === 'ALL') return true;
      const target = Number(selStoryIso.value);
      const val = (sIdx != null) ? Number(sIdx) : 0;
      if (chkStoryBelow && chkStoryBelow.checked) return val <= target;
      return val === target;
    }

    function applyStoryFilter() {
      const edgesOn = !!(document.getElementById('chkEdges') && document.getElementById('chkEdges').checked);
      pickableMeshes.forEach(m => {
        const sIdx = (m.userData && m.userData.story_index != null) ? m.userData.story_index : 0;
        m.visible = isStoryMatch(sIdx);
      });
      edgeLines.forEach(ln => {
        const sIdx = (ln.userData && ln.userData.story_index != null) ? ln.userData.story_index : 0;
        ln.visible = edgesOn && isStoryMatch(sIdx);
      });
      anaObjects.forEach(obj => {
        const sIdx = (obj.userData && obj.userData.story_index != null) ? obj.userData.story_index : 0;
        obj.visible = isStoryMatch(sIdx);
      });
      requestRender();
    }

    if (selStoryIso) selStoryIso.addEventListener('change', applyStoryFilter);
    if (chkStoryBelow) chkStoryBelow.addEventListener('change', applyStoryFilter);
    const chkEdgesEl = document.getElementById('chkEdges');
    if (chkEdgesEl) chkEdgesEl.addEventListener('change', applyStoryFilter);

    // 5. Chuyển đổi chế độ Physical 3D <-> Kết hợp <-> Analytical 3D
    const physLayerKeys = ['col', 'neck', 'beam', 'tie', 'plinth', 'slab1', 'slab', 'balcony', 'stair', 'fnd', 'wall'];
    const vmodeBtns = document.querySelectorAll('button[data-vmode]');

    function getLayerCheckboxState(k) {
      const inp = document.querySelector('input[data-layer="' + k + '"]');
      return inp ? !!inp.checked : true;
    }

    function applyViewMode3d(mode) {
      currentViewMode = mode || 'physical';
      vmodeBtns.forEach(b => b.classList.toggle('active', b.getAttribute('data-vmode') === currentViewMode));

      if (currentViewMode === 'analytical') {
        physLayerKeys.forEach(k => { if (layerGroups[k]) layerGroups[k].visible = false; });
        layerGroups.analytical.visible = true;
        layerGroups.fem_links.visible = true;
      } else if (currentViewMode === 'hybrid') {
        physLayerKeys.forEach(k => { if (layerGroups[k]) layerGroups[k].visible = getLayerCheckboxState(k); });
        layerGroups.analytical.visible = true;
        layerGroups.fem_links.visible = true;
        pickableMeshes.forEach(m => { m.material = getHybridMatFor(m); });
      } else {
        physLayerKeys.forEach(k => { if (layerGroups[k]) layerGroups[k].visible = getLayerCheckboxState(k); });
        layerGroups.analytical.visible = false;
        layerGroups.fem_links.visible = getLayerCheckboxState('fem_links');
        pickableMeshes.forEach(m => {
          m.material = xrayEnabled ? xrayConcreteMat : getMeshDisplayMat(m);
        });
      }
      syncClippingPlanes();
      applyStoryFilter();
    }

    vmodeBtns.forEach(b => {
      b.addEventListener('click', () => applyViewMode3d(b.getAttribute('data-vmode')));
    });

    // Giữ đồng bộ vật liệu khi chuyển chế độ màu hoặc bật X-ray lúc đang ở Kết hợp / Sơ đồ tính
    if (btnModeType) btnModeType.addEventListener('click', () => { if (currentViewMode !== 'physical') applyViewMode3d('physical'); });
    if (btnModeStatus) btnModeStatus.addEventListener('click', () => { if (currentViewMode !== 'physical') applyViewMode3d('physical'); });
    if (chkXray && ALLOW_XRAY) {
      chkXray.addEventListener('change', () => {
        if (currentViewMode !== 'physical') applyViewMode3d('physical');
        syncClippingPlanes();
      });
    }
    syncClippingPlanes();
"""
