(function() {
  "use strict";

  const SLAB_H_OPTS = [80, 90, 100, 110, 120, 130, 140, 150, 160, 180, 200, 220, 250];
  const UPPER_MODES = ["Sàn chính", "Sân thượng", "Cầu thang", "Trống"];
  const CUSTOM_MODES = ["Sàn chính", "Sân thượng", "Cầu thang"];
  const GROUND_MODES = ["Sàn chính", "Cầu thang", "Trống"];
  const CONSOLE_B_OPTS = [150, 180, 200, 220, 250, 300, 350, 400];
  const CONSOLE_H_OPTS = [200, 250, 300, 350, 400, 450, 500, 600];
  const EDGE_B_OPTS = [120, 150, 180, 200, 220, 250, 300, 350];
  const EDGE_H_OPTS = [200, 220, 250, 300, 350, 400, 450, 500];

  function evalSlabWarn(hMm, recH, lShortM, isCant, isGround) {
    const hi = Math.max(60, Number(hMm || 120));
    const rh = Math.max(80, Number(recH || 100));
    const minAbs = isGround ? 80 : 100;
    const ratioDiv = isCant ? 12.0 : 40.0;
    const ratioH = (Number(lShortM || 0) * 1000.0) / ratioDiv;
    const tooThin = hi < minAbs;
    const belowRec = hi < rh;
    const belowRatio = (!isGround && Number(lShortM || 0) > 0.5 && hi < ratioH - 1.0);
    if (!tooThin && !belowRec && !belowRatio) {
      return { warn: false, msg: `Đạt sơ bộ (h=${hi} ≥ ${rh} mm)` };
    }
    if (tooThin) return { warn: true, msg: `⚠️ h=${hi}mm < ${minAbs}mm (mỏng hơn chuẩn TCVN 5574 & sơ bộ ${rh}mm)` };
    if (belowRec) return { warn: true, msg: `⚠️ h=${hi}mm nhỏ hơn sơ bộ TCVN ${rh}mm (thiếu ${rh - hi}mm)` };
    return { warn: true, msg: `⚠️ h=${hi}mm nhỏ hơn tỷ lệ nhịp L/${ratioDiv} (L=${Number(lShortM).toFixed(2)}m)` };
  }

  function dedupSortedCoords(vals, tol) {
    const t = tol || 0.25;
    const sorted = vals.slice().sort((a, b) => a - b);
    const out = [];
    for (let i = 0; i < sorted.length; i++) {
      if (out.length === 0 || Math.abs(sorted[i] - out[out.length - 1]) >= t) {
        out.push(Number(sorted[i].toFixed(3)));
      }
    }
    return out;
  }

  function polygonAreaM2(pts) {
    if (!Array.isArray(pts) || pts.length < 3) return 0.0;
    let acc = 0.0;
    const n = pts.length;
    for (let i = 0; i < n; i++) {
      const a = pts[i], b = pts[(i + 1) % n];
      acc += (Number(a[0]) * Number(b[1]) - Number(b[0]) * Number(a[1]));
    }
    return Number((Math.abs(acc) * 0.5).toFixed(2));
  }

  function classifyWorkMode(lxM, lyM) {
    const a = Math.max(0.2, Number(lxM || 0.2));
    const b = Math.max(0.2, Number(lyM || 0.2));
    const ratio = Math.max(a, b) / Math.min(a, b);
    if (ratio < 2.0) return { work_code: "2_way", work_label: "Bản 2 phương" };
    if (a <= b) return { work_code: "1_way_x", work_label: "Bản 1 phương (phương X)" };
    return { work_code: "1_way_y", work_label: "Bản 1 phương (phương Y)" };
  }

  function createCustomSlabFromPoints(pts, state) {
    if (!Array.isArray(pts) || pts.length < 3) return null;
    const arrPts = pts.slice(0, 4).map(pt => [Number(Number(pt.xM).toFixed(3)), Number(Number(pt.yM).toFixed(3))]);
    const areaM2 = polygonAreaM2(arrPts);
    if (areaM2 < 0.05) return null;
    const xs = arrPts.map(p => p[0]), ys = arrPts.map(p => p[1]);
    const x0 = Number(Math.min(...xs).toFixed(3)), x1 = Number(Math.max(...xs).toFixed(3));
    const y0 = Number(Math.min(...ys).toFixed(3)), y1 = Number(Math.max(...ys).toFixed(3));
    const lxM = Number(Math.max(0.2, x1 - x0).toFixed(2));
    const lyM = Number(Math.max(0.2, y1 - y0).toFixed(2));

    const existingIds = new Set((state.panels || []).map(p => p.id));
    let nextNo = 1;
    while (existingIds.has(`CS-${nextNo}`)) nextNo += 1;
    const cid = `CS-${nextNo}`;
    const ptag = `ST${nextNo}`;
    const hMm = Math.max(80, Math.min(300, Number(state.defaultSlabH || (state.isGround ? 100 : 120))));
    const lShort = Math.min(lxM, lyM);
    const recH = Math.max(state.isGround ? 80 : 100, Math.min(250, Math.ceil(((lShort * 1000.0) / 35.0) / 10.0) * 10));
    const wm = classifyWorkMode(lxM, lyM);
    const sw = evalSlabWarn(hMm, recH, lShort, false, state.isGround);
    const labels = state.roomFunctionLabels || ["Phòng ngủ"];
    const prefFn = state.isGround ? "Phòng khách" : "Phòng ngủ";
    const fnLbl = labels.includes(prefFn) ? prefFn : labels[0];

    return {
      id: cid,
      kind: "custom_slab",
      bay_key: cid,
      parent_bay_key: cid,
      panel_tag: ptag,
      mode: "Sàn chính",
      active: true,
      func_label: fnLbl,
      points: arrPts,
      x0_m: x0, y0_m: y0, x1_m: x1, y1_m: y1,
      lx_m: lxM, ly_m: lyM,
      area_m2: areaM2,
      cantilever_m: 0.0,
      h_mm: hMm,
      rec_h_mm: recH,
      work_code: wm.work_code,
      work_label: wm.work_label,
      is_smaller_than_prelim: sw.warn,
      size_warning: sw.warn ? sw.msg : ""
    };
  }

  function recomputeBalconyGeom(p, state) {
    if (p.kind !== "balcony") return;
    const W = Number(state.widthM || 4.5), L = Number(state.lengthM || 16.5);
    const isHoriz = (p.bay_key === "BC-FRONT" || p.bay_key === "BC-REAR");
    const hostL = Number(Math.max(0.5, isHoriz ? W : L).toFixed(2));
    p.bc_host_len_m = hostL;

    let s0 = Number(p.bc_start_m || 0.0);
    if (!Number.isFinite(s0)) s0 = 0.0;
    s0 = Number(Math.max(0.0, Math.min(Math.max(0.0, hostL - 0.4), s0)).toFixed(2));
    let bl = Number(p.bc_length_m || 0.0);
    if (!Number.isFinite(bl) || bl <= 0.05) bl = hostL - s0;
    bl = Number(Math.max(0.4, Math.min(Math.max(0.4, hostL - s0), bl)).toFixed(2));
    p.bc_start_m = s0;
    p.bc_length_m = bl;

    if (p.has_console_beams === undefined) p.has_console_beams = true;
    p.console_b_mm = Math.max(150, Math.min(400, Number(p.console_b_mm || 200)));
    p.console_h_mm = Math.max(200, Math.min(600, Number(p.console_h_mm || 350)));
    if (p.has_edge_beam === undefined) p.has_edge_beam = true;
    p.edge_b_mm = Math.max(120, Math.min(350, Number(p.edge_b_mm || 150)));
    p.edge_h_mm = Math.max(200, Math.min(500, Number(p.edge_h_mm || 250)));

    const v = p.active ? Math.max(0.3, Math.min(2.5, Number(p.cantilever_m || 1.0))) : 0.0;
    p.cantilever_m = Number(v.toFixed(2));
    const s1 = Number(Math.min(hostL, s0 + bl).toFixed(3));

    if (p.bay_key === "BC-FRONT") { p.x0_m = s0; p.y0_m = -v; p.x1_m = s1; p.y1_m = 0; }
    else if (p.bay_key === "BC-REAR") { p.x0_m = s0; p.y0_m = L; p.x1_m = s1; p.y1_m = L + v; }
    else if (p.bay_key === "BC-LEFT") { p.x0_m = -v; p.y0_m = s0; p.x1_m = 0; p.y1_m = s1; }
    else if (p.bay_key === "BC-RIGHT") { p.x0_m = W; p.y0_m = s0; p.x1_m = W + v; p.y1_m = s1; }

    p.lx_m = p.active ? Number(Math.abs(p.x1_m - p.x0_m).toFixed(2)) : 0.0;
    p.ly_m = p.active ? Number(Math.abs(p.y1_m - p.y0_m).toFixed(2)) : 0.0;
    p.area_m2 = Number((p.lx_m * p.ly_m).toFixed(2));
    const spanC = Math.max(0.5, v || 1.0);
    p.rec_h_mm = Math.max(100, Math.min(220, Math.ceil((spanC * 1000.0 / 10.0) / 10.0) * 10));
  }

  function buildBalconyPreviewBeams(p, state) {
    if (!p || p.kind !== "balcony" || !p.active || Number(p.cantilever_m || 0) <= 0.01) return [];
    const W = Number(state.widthM || 4.5), L = Number(state.lengthM || 16.5);
    const v = Number(p.cantilever_m || 0);
    const s0 = Number(p.bc_start_m || 0);
    const hostL = (p.bay_key === "BC-FRONT" || p.bay_key === "BC-REAR") ? W : L;
    const s1 = Number(Math.min(hostL, s0 + Number(p.bc_length_m || hostL)).toFixed(3));
    if (s1 - s0 < 0.30) return [];

    const axisCoords = (p.bay_key === "BC-FRONT" || p.bay_key === "BC-REAR")
      ? (state.gridX || [0, W])
      : (state.gridY || [0, L]);
    const segs = [];

    if (p.has_console_beams) {
      const rawPos = [s0, s1];
      axisCoords.forEach(ax => {
        if (ax > s0 + 0.35 && ax < s1 - 0.35) rawPos.push(ax);
      });
      const cPos = dedupSortedCoords(rawPos, 0.25);
      cPos.forEach((cp, idx) => {
        let x1 = 0, y1 = 0, x2 = 0, y2 = 0;
        if (p.bay_key === "BC-FRONT") { x1 = cp; y1 = 0; x2 = cp; y2 = -v; }
        else if (p.bay_key === "BC-REAR") { x1 = cp; y1 = L; x2 = cp; y2 = L + v; }
        else if (p.bay_key === "BC-LEFT") { x1 = 0; y1 = cp; x2 = -v; y2 = cp; }
        else { x1 = W; y1 = cp; x2 = W + v; y2 = cp; }
        segs.push({
          role: "console",
          label: `DCX${idx + 1}`,
          x1_m: x1, y1_m: y1, x2_m: x2, y2_m: y2,
          b_mm: Number(p.console_b_mm || 200),
          h_mm: Number(p.console_h_mm || 350)
        });
      });
    }

    if (p.has_edge_beam) {
      let x1 = 0, y1 = 0, x2 = 0, y2 = 0;
      if (p.bay_key === "BC-FRONT") { x1 = s0; y1 = -v; x2 = s1; y2 = -v; }
      else if (p.bay_key === "BC-REAR") { x1 = s0; y1 = L + v; x2 = s1; y2 = L + v; }
      else if (p.bay_key === "BC-LEFT") { x1 = -v; y1 = s0; x2 = -v; y2 = s1; }
      else { x1 = W + v; y1 = s0; x2 = W + v; y2 = s1; }
      segs.push({
        role: "edge",
        label: "DM",
        x1_m: x1, y1_m: y1, x2_m: x2, y2_m: y2,
        b_mm: Number(p.edge_b_mm || 150),
        h_mm: Number(p.edge_h_mm || 250)
      });
    }
    return segs;
  }

  function deleteSelectedSlabPanel(state, helpers) {
    if (state.locked || state.notDrawn) return false;
    if (state.selectedKind !== "panel" || !state.selectedId) return false;
    const idx = (state.panels || []).findIndex(p => p.id === state.selectedId);
    if (idx < 0) return false;
    const sel = state.panels[idx];
    if (sel.kind !== "custom_slab" && !sel.active) return false;
    helpers.pushUndo();
    if (sel.kind === "custom_slab") {
      state.panels.splice(idx, 1);
      state.selectedId = null;
      state.selectedKind = null;
    } else if (sel.kind === "balcony") {
      sel.active = false;
      sel.cantilever_m = 0.0;
      recomputeBalconyGeom(sel, state);
    } else {
      sel.active = false;
      sel.mode = "Trống";
    }
    state.dirty = true;
    helpers.renderAll();
    return true;
  }

  function findBayKey(xM, yM, state) {
    const gx = state.gridX || [0, state.widthM];
    const gy = state.gridY || [0, state.lengthM];
    let ix = 0, iy = 0;
    for (let i = 0; i < gx.length - 1; i++) {
      if (xM >= gx[i] - 0.01 && xM <= gx[i + 1] + 0.01) { ix = i; break; }
    }
    for (let j = 0; j < gy.length - 1; j++) {
      if (yM >= gy[j] - 0.01 && yM <= gy[j + 1] + 0.01) { iy = j; break; }
    }
    return `${ix}-${iy}`;
  }

  function nearestVal(arr, val) {
    let best = arr[0] || 0, bd = 1e9;
    for (let i = 0; i < arr.length; i++) {
      const d = Math.abs(arr[i] - val);
      if (d < bd) { bd = d; best = arr[i]; }
    }
    return { val: best, dist: bd };
  }

  function getSlabExtents(state) {
    let minX = 0, maxX = state.widthM, minY = 0, maxY = state.lengthM;
    (state.panels || []).forEach(p => {
      if (!p.active) return;
      if (p.kind === "balcony") recomputeBalconyGeom(p, state);
      if (p.kind === "custom_slab" && Array.isArray(p.points) && p.points.length >= 3) {
        p.points.forEach(pt => {
          minX = Math.min(minX, Number(pt[0]));
          maxX = Math.max(maxX, Number(pt[0]));
          minY = Math.min(minY, Number(pt[1]));
          maxY = Math.max(maxY, Number(pt[1]));
        });
      } else {
        minX = Math.min(minX, p.x0_m);
        maxX = Math.max(maxX, p.x1_m);
        minY = Math.min(minY, p.y0_m);
        maxY = Math.max(maxY, p.y1_m);
      }
    });
    return { minX, maxX, minY, maxY };
  }

  function arrowSvg(x1, y1, x2, y2, col) {
    const dx = x2 - x1, dy = y2 - y1;
    const len = Math.hypot(dx, dy);
    if (len < 12) return "";
    const ux = dx / len, uy = dy / len;
    const px = -uy, py = ux;
    const ah = 5.5, aw = 3.2;
    const a1 = `${x2 - ux * ah + px * aw},${y2 - uy * ah + py * aw} ${x2},${y2} ${x2 - ux * ah - px * aw},${y2 - uy * ah - py * aw}`;
    const a2 = `${x1 + ux * ah + px * aw},${y1 + uy * ah + py * aw} ${x1},${y1} ${x1 + ux * ah - px * aw},${y1 + uy * ah - py * aw}`;
    return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${col}" stroke-width="1.2" stroke-opacity="0.62"/>
            <polyline points="${a1}" fill="none" stroke="${col}" stroke-width="1.2" stroke-opacity="0.72"/>
            <polyline points="${a2}" fill="none" stroke="${col}" stroke-width="1.2" stroke-opacity="0.72"/>`;
  }

  function renderSlabsSVG(svg, state, worldToSvg) {
    const dark = state.dark;
    const PX_M = state.PX_M;
    const gridCol = dark ? "rgba(148,163,184,0.30)" : "rgba(71,85,105,0.34)";
    const dimCol = dark ? "#94a3b8" : "#334155";
    const txtCol = dark ? "#f1f5f9" : "#0f172a";
    const subCol = dark ? "#cbd5e1" : "#475569";
    const pillBg = dark ? "rgba(8,15,28,0.88)" : "rgba(255,255,255,0.92)";

    const spanW = (state.landscape ? state.lengthM : state.widthM) * PX_M;
    const spanH = (state.landscape ? state.widthM : state.lengthM) * PX_M;

    let parts = [];
    let bcBeamPreviewParts = [];
    parts.push(`<defs>
      <pattern id="cadDotGrid" width="30" height="30" patternUnits="userSpaceOnUse">
        <circle cx="1" cy="1" r="0.9" fill="${dark ? 'rgba(148,163,184,0.14)' : 'rgba(100,116,139,0.16)'}"/>
      </pattern>
      <pattern id="voidHatch" width="12" height="12" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
        <line x1="0" y1="0" x2="0" y2="12" stroke="${dark ? 'rgba(248,113,113,0.28)' : 'rgba(220,38,38,0.26)'}" stroke-width="1.2"/>
      </pattern>
      <pattern id="opHatch" width="10" height="10" patternUnits="userSpaceOnUse" patternTransform="rotate(-45)">
        <line x1="0" y1="0" x2="0" y2="10" stroke="#f59e0b" stroke-opacity="0.45" stroke-width="1.2"/>
      </pattern>
    </defs>`);
    parts.push(`<rect x="0" y="0" width="100%" height="100%" fill="url(#cadDotGrid)"/>`);
    parts.push(`<g id="viewport" transform="translate(${state.tx},${state.ty}) scale(${state.scale})">`);

    // 1. Lưới trục & bong bóng trục TCVN + Dim bước nhịp
    const gx = state.gridX || [0, state.widthM];
    const gy = state.gridY || [0, state.lengthM];
    const gxL = state.gridXLabels || gx.map((_, i) => String(i + 1));
    const gyL = state.gridYLabels || gy.map((_, i) => String.fromCharCode(65 + i));

    gx.forEach((xM, i) => {
      const p0 = worldToSvg(xM, 0), p1 = worldToSvg(xM, state.lengthM);
      if (!state.landscape) {
        parts.push(`<line x1="${p0.x}" y1="${-48}" x2="${p0.x}" y2="${spanH + 64}" stroke="${gridCol}" stroke-width="1.05" stroke-dasharray="9 4 2 4"/>`);
        parts.push(`<circle cx="${p0.x}" cy="${spanH + 80}" r="14" fill="${dark ? '#1e293b' : '#fff'}" stroke="#38bdf8" stroke-width="1.5"/>`);
        parts.push(`<text x="${p0.x}" y="${spanH + 84}" text-anchor="middle" fill="${txtCol}" font-size="11" font-weight="700">${gxL[i] || (i + 1)}</text>`);
      } else {
        parts.push(`<line x1="${-48}" y1="${p0.y}" x2="${spanW + 64}" y2="${p1.y}" stroke="${gridCol}" stroke-width="1.05" stroke-dasharray="9 4 2 4"/>`);
        parts.push(`<circle cx="${-66}" cy="${p0.y}" r="14" fill="${dark ? '#1e293b' : '#fff'}" stroke="#38bdf8" stroke-width="1.5"/>`);
        parts.push(`<text x="${-66}" y="${p0.y + 4}" text-anchor="middle" fill="${txtCol}" font-size="11" font-weight="700">${gxL[i] || (i + 1)}</text>`);
      }
    });

    gy.forEach((yM, i) => {
      const p0 = worldToSvg(0, yM), p1 = worldToSvg(state.widthM, yM);
      if (!state.landscape) {
        parts.push(`<line x1="${-64}" y1="${p0.y}" x2="${spanW + 48}" y2="${p1.y}" stroke="${gridCol}" stroke-width="1.05" stroke-dasharray="9 4 2 4"/>`);
        parts.push(`<circle cx="${-80}" cy="${p0.y}" r="14" fill="${dark ? '#1e293b' : '#fff'}" stroke="#38bdf8" stroke-width="1.5"/>`);
        parts.push(`<text x="${-80}" y="${p0.y + 4}" text-anchor="middle" fill="${txtCol}" font-size="11" font-weight="700">${gyL[i] || String.fromCharCode(65 + i)}</text>`);
      } else {
        parts.push(`<line x1="${p0.x}" y1="${-48}" x2="${p1.x}" y2="${spanH + 64}" stroke="${gridCol}" stroke-width="1.05" stroke-dasharray="9 4 2 4"/>`);
        parts.push(`<circle cx="${p0.x}" cy="${spanH + 80}" r="14" fill="${dark ? '#1e293b' : '#fff'}" stroke="#38bdf8" stroke-width="1.5"/>`);
        parts.push(`<text x="${p0.x}" y="${spanH + 84}" text-anchor="middle" fill="${txtCol}" font-size="11" font-weight="700">${gyL[i] || String.fromCharCode(65 + i)}</text>`);
      }
    });

    if (state.showDims) {
      for (let i = 0; i < gy.length - 1; i++) {
        const a = worldToSvg(0, gy[i]), b = worldToSvg(0, gy[i + 1]);
        const dMm = Math.round((gy[i + 1] - gy[i]) * 1000);
        if (!state.landscape) {
          const dx = -40;
          parts.push(`<line x1="${dx}" y1="${a.y}" x2="${dx}" y2="${b.y}" stroke="${dimCol}" stroke-width="1"/>`);
          parts.push(`<text x="${dx - 6}" y="${(a.y + b.y) * 0.5}" text-anchor="middle" fill="${dimCol}" font-size="9.2" font-weight="600" transform="rotate(-90 ${dx - 6} ${(a.y + b.y) * 0.5})">${dMm}</text>`);
        } else {
          const dy = spanH + 42;
          parts.push(`<line x1="${a.x}" y1="${dy}" x2="${b.x}" y2="${dy}" stroke="${dimCol}" stroke-width="1"/>`);
          parts.push(`<text x="${(a.x + b.x) * 0.5}" y="${dy - 5}" text-anchor="middle" fill="${dimCol}" font-size="9.2" font-weight="600">${dMm}</text>`);
        }
      }
      for (let i = 0; i < gx.length - 1; i++) {
        const a = worldToSvg(gx[i], 0), b = worldToSvg(gx[i + 1], 0);
        const dMm = Math.round((gx[i + 1] - gx[i]) * 1000);
        if (!state.landscape) {
          const dy = spanH + 42;
          parts.push(`<line x1="${a.x}" y1="${dy}" x2="${b.x}" y2="${dy}" stroke="${dimCol}" stroke-width="1"/>`);
          parts.push(`<text x="${(a.x + b.x) * 0.5}" y="${dy - 5}" text-anchor="middle" fill="${dimCol}" font-size="9.2" font-weight="600">${dMm}</text>`);
        } else {
          const dx = -40;
          parts.push(`<line x1="${dx}" y1="${a.y}" x2="${dx}" y2="${b.y}" stroke="${dimCol}" stroke-width="1"/>`);
          parts.push(`<text x="${dx - 6}" y="${(a.y + b.y) * 0.5}" text-anchor="middle" fill="${dimCol}" font-size="9.2" font-weight="600" transform="rotate(-90 ${dx - 6} ${(a.y + b.y) * 0.5})">${dMm}</text>`);
        }
      }
    }

    // 2. Vẽ các Ô sàn (kể cả ô con tự tách), Sàn vẽ thêm 4 điểm (<polygon>) & Ban công 4 phía
    let activePanels = 0, smallCount = 0, totalAreaM2 = 0;
    (state.panels || []).forEach(p => {
      if (p.kind === "balcony") recomputeBalconyGeom(p, state);
      const isSel = (state.selectedKind === "panel" && state.selectedId === p.id);

      // Ban công chưa bật -> vẽ nút mờ nhẹ bên ngoài khi đang mở khóa để click bật nhanh
      if (p.kind === "balcony" && !p.active) {
        if (state.locked) return;
        let bx0 = 0, by0 = 0, bx1 = 0, by1 = 0;
        const stub = 0.55;
        if (p.bay_key === "BC-FRONT") { bx0 = 0.6; bx1 = Math.max(1.6, state.widthM - 0.6); by0 = -stub; by1 = -0.08; }
        else if (p.bay_key === "BC-REAR") { bx0 = 0.6; bx1 = Math.max(1.6, state.widthM - 0.6); by0 = state.lengthM + 0.08; by1 = state.lengthM + stub; }
        else if (p.bay_key === "BC-LEFT") { bx0 = -stub; bx1 = -0.08; by0 = 1.0; by1 = Math.max(2.5, state.lengthM - 1.0); }
        else { bx0 = state.widthM + 0.08; bx1 = state.widthM + stub; by0 = 1.0; by1 = Math.max(2.5, state.lengthM - 1.0); }
        const pA = worldToSvg(bx0, by0), pB = worldToSvg(bx1, by1);
        const rx = Math.min(pA.x, pB.x), ry = Math.min(pA.y, pB.y);
        const rw = Math.max(18, Math.abs(pB.x - pA.x)), rh = Math.max(16, Math.abs(pB.y - pA.y));
        parts.push(`<g class="slab-node" data-id="${p.id}" style="cursor:pointer;opacity:${isSel ? 1 : 0.45};">
          <rect x="${rx}" y="${ry}" width="${rw}" height="${rh}" rx="4" fill="rgba(56,189,248,0.10)" stroke="${isSel ? '#38bdf8' : '#64748b'}" stroke-width="1.2" stroke-dasharray="4 3"/>
          <text x="${rx + rw * 0.5}" y="${ry + rh * 0.5 + 3}" text-anchor="middle" fill="${subCol}" font-size="8.2" font-weight="600">+ ${p.panel_tag}</text>
        </g>`);
        return;
      }

      // Ô sàn vẽ thêm 4 điểm (custom_slab -> <polygon>)
      if (p.kind === "custom_slab") {
        if (!p.active) return;
        const rawPts = (Array.isArray(p.points) && p.points.length >= 3)
          ? p.points
          : [[p.x0_m, p.y0_m], [p.x1_m, p.y0_m], [p.x1_m, p.y1_m], [p.x0_m, p.y1_m]];
        const svgPts = rawPts.map(pt => worldToSvg(Number(pt[0]), Number(pt[1])));
        const xsS = svgPts.map(pt => pt.x), ysS = svgPts.map(pt => pt.y);
        const rw = Math.max(16, Math.max(...xsS) - Math.min(...xsS));
        const rh = Math.max(16, Math.max(...ysS) - Math.min(...ysS));
        const cx = xsS.reduce((a, b) => a + b, 0) / svgPts.length;
        const cy = ysS.reduce((a, b) => a + b, 0) / svgPts.length;

        activePanels += 1;
        const areaVal = Number(p.area_m2 || polygonAreaM2(rawPts) || 0);
        p.area_m2 = areaVal;
        totalAreaM2 += areaVal;
        const lShort = Math.min(Number(p.lx_m || 1), Number(p.ly_m || 1));
        const sw = evalSlabWarn(p.h_mm, p.rec_h_mm, lShort, false, state.isGround);
        p.is_smaller_than_prelim = sw.warn;
        if (sw.warn) smallCount += 1;

        let fillCol = dark ? "rgba(20,184,166,0.24)" : "rgba(20,184,166,0.18)";
        let strokeCol = dark ? "#2dd4bf" : "#0d9488";
        if (sw.warn) { fillCol = dark ? "rgba(239,68,68,0.26)" : "rgba(239,68,68,0.20)"; strokeCol = "#ef4444"; }
        else if (p.mode === "Sân thượng") { fillCol = dark ? "rgba(16,185,129,0.24)" : "rgba(16,185,129,0.18)"; strokeCol = "#10b981"; }
        else if (p.mode === "Cầu thang") { fillCol = dark ? "rgba(245,158,11,0.24)" : "rgba(245,158,11,0.18)"; strokeCol = "#f59e0b"; }

        const polyStr = svgPts.map(pt => `${pt.x.toFixed(1)},${pt.y.toFixed(1)}`).join(" ");
        const vDots = isSel
          ? svgPts.map(pt => `<circle cx="${pt.x}" cy="${pt.y}" r="3.6" fill="#2dd4bf" stroke="#0f172a" stroke-width="1"/>`).join("")
          : "";
        const lbl1 = `${p.panel_tag} (4đ) • h=${p.h_mm}mm`;
        const lbl2 = sw.warn ? `⚠ < SB (${p.rec_h_mm}mm)` : `${p.func_label} (${areaVal.toFixed(1)}m²)`;
        const boxW = Math.max(54, Math.min(Math.max(rw - 6, 66), Math.max(lbl1.length * 4.8 + 10, lbl2.length * 4.4 + 10, 82)));

        parts.push(`<g class="slab-node custom-slab-node" data-id="${p.id}" style="cursor:pointer;">
          <polygon points="${polyStr}" fill="${fillCol}" stroke="${isSel ? '#38bdf8' : strokeCol}" stroke-width="${isSel ? 2.8 : 1.6}"/>
          ${vDots}
          <rect x="${cx - boxW * 0.5}" y="${cy - 14}" width="${boxW}" height="27" rx="4" fill="${pillBg}" stroke="${isSel ? '#38bdf8' : (sw.warn ? '#ef4444' : strokeCol)}" stroke-width="0.9"/>
          <text x="${cx}" y="${cy - 2}" text-anchor="middle" fill="${txtCol}" font-size="8.4" font-weight="700">${lbl1}</text>
          <text x="${cx}" y="${cy + 9.5}" text-anchor="middle" fill="${sw.warn ? '#f87171' : subCol}" font-size="7.6" font-weight="${sw.warn ? '800' : '600'}">${lbl2}</text>
        </g>`);
        return;
      }

      const pA = worldToSvg(p.x0_m, p.y0_m), pB = worldToSvg(p.x1_m, p.y1_m);
      const rx = Math.min(pA.x, pB.x), ry = Math.min(pA.y, pB.y);
      const rw = Math.max(12, Math.abs(pB.x - pA.x)), rh = Math.max(12, Math.abs(pB.y - pA.y));
      const cx = rx + rw * 0.5, cy = ry + rh * 0.5;

      if (!p.active || p.mode === "Trống") {
        const voidLbl = `Ô ${p.bay_key} — TRỐNG`;
        const vw = Math.max(46, Math.min(Math.max(rw - 6, 56), voidLbl.length * 4.8 + 12));
        parts.push(`<g class="slab-node" data-id="${p.id}" style="cursor:pointer;">
          <rect x="${rx + 2}" y="${ry + 2}" width="${rw - 4}" height="${rh - 4}" fill="url(#voidHatch)" stroke="${isSel ? '#38bdf8' : '#64748b'}" stroke-width="${isSel ? 2.2 : 1.1}" stroke-dasharray="5 3"/>
          <line x1="${rx + 4}" y1="${ry + 4}" x2="${rx + rw - 4}" y2="${ry + rh - 4}" stroke="rgba(248,113,113,0.40)" stroke-width="1.1"/>
          <line x1="${rx + rw - 4}" y1="${ry + 4}" x2="${rx + 4}" y2="${ry + rh - 4}" stroke="rgba(248,113,113,0.40)" stroke-width="1.1"/>
          <rect x="${cx - vw * 0.5}" y="${cy - 10}" width="${vw}" height="20" rx="4" fill="${pillBg}" stroke="${isSel ? '#38bdf8' : '#ef4444'}" stroke-width="0.8"/>
          <text x="${cx}" y="${cy + 3}" text-anchor="middle" fill="#f87171" font-size="8.2" font-weight="700">${voidLbl}</text>
        </g>`);
        return;
      }

      activePanels += 1;
      totalAreaM2 += Number(p.area_m2 || 0);
      const lShort = (p.kind === "balcony") ? Math.max(0.5, p.cantilever_m) : Math.min(p.lx_m, p.ly_m);
      const sw = evalSlabWarn(p.h_mm, p.rec_h_mm, lShort, p.kind === "balcony", state.isGround);
      p.is_smaller_than_prelim = sw.warn;
      if (sw.warn) smallCount += 1;

      let fillCol = dark ? "rgba(14,165,233,0.22)" : "rgba(14,165,233,0.18)";
      let strokeCol = dark ? "#38bdf8" : "#0284c7";
      if (sw.warn) { fillCol = dark ? "rgba(239,68,68,0.26)" : "rgba(239,68,68,0.20)"; strokeCol = "#ef4444"; }
      else if (p.kind === "balcony") { fillCol = dark ? "rgba(168,85,247,0.24)" : "rgba(168,85,247,0.18)"; strokeCol = "#a855f7"; }
      else if (p.mode === "Sân thượng") { fillCol = dark ? "rgba(16,185,129,0.22)" : "rgba(16,185,129,0.18)"; strokeCol = "#10b981"; }
      else if (p.mode === "Cầu thang") { fillCol = dark ? "rgba(245,158,11,0.22)" : "rgba(245,158,11,0.18)"; strokeCol = "#f59e0b"; }

      let dirArrows = "";
      const axLen = Math.min(rw * 0.34, 48);
      const ayLen = Math.min(rh * 0.34, 48);
      const wc = p.work_code || "2_way";
      if (wc === "2_way") {
        dirArrows += arrowSvg(cx - axLen, cy, cx + axLen, cy, strokeCol);
        dirArrows += arrowSvg(cx, cy - ayLen, cx, cy + ayLen, strokeCol);
      } else if (wc === "1_way_x") {
        if (!state.landscape) dirArrows += arrowSvg(cx - axLen, cy, cx + axLen, cy, strokeCol);
        else dirArrows += arrowSvg(cx, cy - ayLen, cx, cy + ayLen, strokeCol);
      } else if (wc === "1_way_y") {
        if (!state.landscape) dirArrows += arrowSvg(cx, cy - ayLen, cx, cy + ayLen, strokeCol);
        else dirArrows += arrowSvg(cx - axLen, cy, cx + axLen, cy, strokeCol);
      } else if (wc === "cantilever") {
        dirArrows += arrowSvg(cx - Math.min(axLen, 22), cy, cx + Math.min(axLen, 22), cy, strokeCol);
      }

      const lbl1 = `${p.panel_tag} • h=${p.h_mm}mm`;
      const lbl2 = sw.warn ? `⚠ < SB (${p.rec_h_mm}mm)` : `${p.func_label} (${Number(p.area_m2 || 0).toFixed(1)}m²)`;
      const boxW = Math.max(54, Math.min(Math.max(rw - 8, 64), Math.max(lbl1.length * 4.9 + 12, lbl2.length * 4.4 + 12, 84)));

      parts.push(`<g class="slab-node" data-id="${p.id}" style="cursor:pointer;">
        <rect x="${rx + 2}" y="${ry + 2}" width="${rw - 4}" height="${rh - 4}" fill="${fillCol}" stroke="${isSel ? '#38bdf8' : strokeCol}" stroke-width="${isSel ? 2.8 : (p.is_subpanel ? 1.5 : 1.3)}" ${p.is_subpanel ? 'stroke-dasharray="6 2"' : ''}/>
        ${dirArrows}
        <rect x="${cx - boxW * 0.5}" y="${cy - 14}" width="${boxW}" height="27" rx="4" fill="${pillBg}" stroke="${isSel ? '#38bdf8' : (sw.warn ? '#ef4444' : 'none')}" stroke-width="0.9"/>
        <text x="${cx}" y="${cy - 2}" text-anchor="middle" fill="${txtCol}" font-size="8.4" font-weight="700">${lbl1}</text>
        <text x="${cx}" y="${cy + 9.5}" text-anchor="middle" fill="${sw.warn ? '#f87171' : subCol}" font-size="7.6" font-weight="${sw.warn ? '800' : '600'}">${lbl2}</text>
      </g>`);

      // Xem trước trực tiếp Dầm console & Dầm môi của Ban công trên CAD Sàn
      if (p.kind === "balcony" && p.active) {
        const prevBeams = buildBalconyPreviewBeams(p, state);
        prevBeams.forEach(bm => {
          const bp1 = worldToSvg(bm.x1_m, bm.y1_m), bp2 = worldToSvg(bm.x2_m, bm.y2_m);
          const wPx = Math.max(4.0, (bm.b_mm / 1000.0) * PX_M * 0.85);
          const colBm = (bm.role === "console") ? "#f59e0b" : "#c084fc";
          bcBeamPreviewParts.push(
            `<line class="bc-beam-preview" x1="${bp1.x}" y1="${bp1.y}" x2="${bp2.x}" y2="${bp2.y}" stroke="${colBm}" stroke-opacity="0.88" stroke-width="${wPx}" stroke-linecap="butt" pointer-events="none"/>`
          );
        });
      }
    });

    // 3. Nền Dầm & Cột đỡ (toggleable via btnGhost; bỏ qua dầm BCBM cũ để tránh trùng nét xem trước trực tiếp)
    if (state.showGhost) {
      (state.supportBeams || []).forEach(bm => {
        if (bm.is_balcony_beam) return;
        const p1 = worldToSvg(bm.x1_m, bm.y1_m), p2 = worldToSvg(bm.x2_m, bm.y2_m);
        const wPx = Math.max(3.5, (Number(bm.b_mm || 200) / 1000.0) * PX_M * 0.65);
        parts.push(`<line x1="${p1.x}" y1="${p1.y}" x2="${p2.x}" y2="${p2.y}" stroke="${dark ? '#64748b' : '#475569'}" stroke-opacity="0.55" stroke-width="${wPx}" pointer-events="none"/>`);
      });
      (state.supportColumns || []).forEach(c => {
        const pA = worldToSvg(c.x0_m, c.y0_m), pB = worldToSvg(c.x1_m, c.y1_m);
        const rx = Math.min(pA.x, pB.x), ry = Math.min(pA.y, pB.y);
        const rw = Math.max(7, Math.abs(pB.x - pA.x)), rh = Math.max(7, Math.abs(pB.y - pA.y));
        parts.push(`<rect x="${rx}" y="${ry}" width="${rw}" height="${rh}" fill="${dark ? '#94a3b8' : '#334155'}" fill-opacity="0.82" stroke="${dark ? '#e2e8f0' : '#0f172a'}" stroke-width="1" pointer-events="none"/>`);
      });
    }

    // Nét xem trước Dầm console / Dầm môi ban công nằm trên lớp dầm đỡ
    if (bcBeamPreviewParts.length) {
      parts.push(`<g id="balconyBeamPreviews" pointer-events="none">${bcBeamPreviewParts.join("")}</g>`);
    }

    // 4. Lỗ mở Giếng trời / Hộp kỹ thuật (tương tác chọn, kéo-thả, Auto-Dim, cảnh báo 2Ø12)
    let opAreaTotal = 0;
    (state.openings || []).forEach(op => {
      const wM = Math.max(0.2, Math.abs(op.x1_m - op.x0_m));
      const lM = Math.max(0.2, Math.abs(op.y1_m - op.y0_m));
      op.width_m = Number(wM.toFixed(2));
      op.length_m = Number(lM.toFixed(2));
      op.need_trimmer_rebar = (Math.max(wM, lM) >= 1.0 - 1e-6);
      opAreaTotal += wM * lM;

      const pA = worldToSvg(op.x0_m, op.y0_m), pB = worldToSvg(op.x1_m, op.y1_m);
      const rx = Math.min(pA.x, pB.x), ry = Math.min(pA.y, pB.y);
      const rw = Math.max(14, Math.abs(pB.x - pA.x)), rh = Math.max(14, Math.abs(pB.y - pA.y));
      const cx = rx + rw * 0.5, cy = ry + rh * 0.5;
      const isSel = (state.selectedKind === "opening" && state.selectedId === op.id);

      if (state.showDims && isSel) {
        const ocx = 0.5 * (op.x0_m + op.x1_m), ocy = 0.5 * (op.y0_m + op.y1_m);
        const nx = nearestVal(gx, ocx), ny = nearestVal(gy, ocy);
        const pC = worldToSvg(ocx, ocy);
        if (nx.dist > 0.04) {
          const pR = worldToSvg(nx.val, ocy);
          parts.push(`<line x1="${pR.x}" y1="${pR.y}" x2="${pC.x}" y2="${pC.y}" stroke="#f87171" stroke-width="1.3" stroke-dasharray="4 3"/>`);
          const mx = 0.5 * (pR.x + pC.x), my = 0.5 * (pR.y + pC.y);
          parts.push(`<rect x="${mx - 22}" y="${my - 13}" width="44" height="12" rx="3" fill="${pillBg}" stroke="#f87171" stroke-width="0.7"/>`);
          parts.push(`<text x="${mx}" y="${my - 4}" text-anchor="middle" fill="#f87171" font-size="8" font-weight="700">${Math.round(nx.dist * 1000)}</text>`);
        }
        if (ny.dist > 0.04) {
          const pR = worldToSvg(ocx, ny.val);
          parts.push(`<line x1="${pR.x}" y1="${pR.y}" x2="${pC.x}" y2="${pC.y}" stroke="#4ade80" stroke-width="1.3" stroke-dasharray="4 3"/>`);
          const mx = 0.5 * (pR.x + pC.x), my = 0.5 * (pR.y + pC.y);
          parts.push(`<rect x="${mx - 22}" y="${my + 2}" width="44" height="12" rx="3" fill="${pillBg}" stroke="#4ade80" stroke-width="0.7"/>`);
          parts.push(`<text x="${mx}" y="${my + 11}" text-anchor="middle" fill="#4ade80" font-size="8" font-weight="700">${Math.round(ny.dist * 1000)}</text>`);
        }
      }

      const tagOp = `${op.name} (${Math.round(wM * 1000)}×${Math.round(lM * 1000)})`;
      const tw = Math.max(tagOp.length * 4.7 + 10, 74);
      parts.push(`<g class="opening-node" data-id="${op.id}" style="cursor:${state.locked ? 'pointer' : 'move'};">
        <rect x="${rx}" y="${ry}" width="${rw}" height="${rh}" fill="url(#opHatch)" stroke="${isSel ? '#38bdf8' : '#f59e0b'}" stroke-width="${isSel ? 2.6 : 1.8}"/>
        <line x1="${rx}" y1="${ry}" x2="${rx + rw}" y2="${ry + rh}" stroke="#f59e0b" stroke-width="1.1"/>
        <line x1="${rx + rw}" y1="${ry}" x2="${rx}" y2="${ry + rh}" stroke="#f59e0b" stroke-width="1.1"/>
        <rect x="${cx - tw * 0.5}" y="${cy - 12}" width="${tw}" height="${op.need_trimmer_rebar ? 23 : 13}" rx="3" fill="${pillBg}" stroke="${isSel ? '#38bdf8' : '#f59e0b'}" stroke-width="0.9"/>
        <text x="${cx}" y="${cy - 2}" text-anchor="middle" fill="#fbbf24" font-size="8" font-weight="800">${tagOp}</text>
        ${op.need_trimmer_rebar ? `<text x="${cx}" y="${cy + 8.5}" text-anchor="middle" fill="#fb923c" font-size="7.4" font-weight="700">⚠ Gia cường 2Ø12</text>` : ""}
      </g>`);
    });

    // 5. Xem trước trực tiếp khi đang Vẽ sàn 4 điểm (tool === "draw_slab")
    if (!state.locked && !state.notDrawn && state.tool === "draw_slab" && Array.isArray(state.slabPolyPts) && state.slabPolyPts.length > 0) {
      const confirmed = state.slabPolyPts.map(pt => worldToSvg(pt.xM, pt.yM));
      const previewList = confirmed.slice();
      if (state.slabPolyHover) previewList.push(worldToSvg(state.slabPolyHover.xM, state.slabPolyHover.yM));
      if (previewList.length >= 3) {
        parts.push(`<polygon points="${previewList.map(p => `${p.x},${p.y}`).join(' ')}" fill="rgba(20,184,166,0.22)" stroke="#2dd4bf" stroke-width="1.8" stroke-dasharray="6 3" pointer-events="none"/>`);
      }
      if (previewList.length >= 2) {
        parts.push(`<polyline points="${previewList.map(p => `${p.x},${p.y}`).join(' ')}" fill="none" stroke="#2dd4bf" stroke-width="2.1" pointer-events="none"/>`);
      }
      if (state.slabPolyHover) {
        const lastW = state.slabPolyPts[state.slabPolyPts.length - 1];
        const segLenMm = Math.round(Math.hypot(state.slabPolyHover.xM - lastW.xM, state.slabPolyHover.yM - lastW.yM) * 1000);
        const pLast = confirmed[confirmed.length - 1];
        const pHov = worldToSvg(state.slabPolyHover.xM, state.slabPolyHover.yM);
        const mx = 0.5 * (pLast.x + pHov.x), my = 0.5 * (pLast.y + pHov.y);
        parts.push(`<rect x="${mx - 26}" y="${my - 14}" width="52" height="14" rx="3" fill="${pillBg}" stroke="#2dd4bf" stroke-width="0.9" pointer-events="none"/>`);
        parts.push(`<text x="${mx}" y="${my - 4}" text-anchor="middle" fill="#2dd4bf" font-size="8.2" font-weight="700" pointer-events="none">${segLenMm}mm</text>`);
      }
      confirmed.forEach((pt, idx) => {
        parts.push(`<circle cx="${pt.x}" cy="${pt.y}" r="5.5" fill="#14b8a6" stroke="#0f172a" stroke-width="1.3" pointer-events="none"/>`);
        parts.push(`<text x="${pt.x}" y="${pt.y + 3}" text-anchor="middle" fill="#0f172a" font-size="8" font-weight="800" pointer-events="none">${idx + 1}</text>`);
      });
    }

    const oP = worldToSvg(0, 0);
    parts.push(`<circle cx="${oP.x}" cy="${oP.y}" r="4.2" fill="#fbbf24" stroke="#0f172a" stroke-width="1.2"/>`);

    if (window.CadOsnapTools) {
      parts.push(window.CadOsnapTools.renderTransformPreviewSVG(state, worldToSvg));
      parts.push(window.CadOsnapTools.renderOsnapMarkerSVG(state.activeSnap, worldToSvg, dark));
    }
    parts.push(`</g>`);
    svg.innerHTML = parts.join("");

    const netArea = Math.max(0, totalAreaM2 - opAreaTotal);
    return { activePanels, openingCount: (state.openings || []).length, smallCount, netArea };
  }

  function renderSlabInspector(inspector, state, helpers) {
    const dis = (state.locked || state.notDrawn) ? "disabled" : "";
    if (state.selectedKind === "opening") {
      const op = (state.openings || []).find(o => o.id === state.selectedId);
      if (op) {
        inspector.innerHTML = `
          <div class="ins-title">🕳️ Lỗ mở sàn — ${op.name}</div>
          ${op.need_trimmer_rebar
            ? `<div class="ins-warn planted">⚠️ Kích thước ≥ 1.0 m: cần bố trí thép gia cường mép <b>2Ø12–2Ø14</b> (tự đồng bộ sang BOQ).</div>`
            : `<div class="ins-ok">✅ Lỗ mở nhỏ &lt; 1.0 m — đặt thép cấu tạo quanh mép lỗ.</div>`}
          <label class="ins-field">Tên lỗ mở<input id="insOpName" type="text" value="${op.name}" ${dis}/></label>
          <div class="ins-row">
            <label class="ins-field">Rộng X (m)<input id="insOpW" type="number" step="0.1" min="0.2" max="4.5" value="${op.width_m.toFixed(2)}" ${dis}/></label>
            <label class="ins-field">Dài Y (m)<input id="insOpL" type="number" step="0.1" min="0.2" max="4.5" value="${op.length_m.toFixed(2)}" ${dis}/></label>
          </div>
          <div class="ins-title" style="margin-top:4px;font-size:11.2px;">↔️ Move lỗ mở (mm)</div>
          <div class="ins-row">
            <label class="ins-field">Move ΔX (mm)<input id="insMoveX" type="number" step="50" value="0" ${dis}/></label>
            <label class="ins-field">Move ΔY (mm)<input id="insMoveY" type="number" step="50" value="0" ${dis}/></label>
          </div>
          <button class="btn" id="btnApplyMove" ${dis}>⚡ Áp dụng Move (ΔX, ΔY)</button>
          <div style="font-size:10.5px;color:var(--muted);padding:4px 6px;border:1px solid var(--border);border-radius:5px;">
            Thuộc ô sàn: <b>${op.bay_key}</b> • Diện tích trừ: <b>${(op.width_m * op.length_m).toFixed(2)} m²</b>
          </div>
          <button class="btn danger" id="btnDelOp" ${dis}>🗑️ Xóa lỗ mở này</button>
        `;
        if (state.locked || state.notDrawn) return;
        document.getElementById("insOpName").onchange = e => { helpers.pushUndo(); op.name = (e.target.value || "").trim() || op.name; state.dirty = true; helpers.renderAll(); };
        const resizeOp = () => {
          const nw = Math.max(0.2, Math.min(4.5, parseFloat(document.getElementById("insOpW").value) || op.width_m));
          const nl = Math.max(0.2, Math.min(4.5, parseFloat(document.getElementById("insOpL").value) || op.length_m));
          helpers.pushUndo();
          const cx = 0.5 * (op.x0_m + op.x1_m), cy = 0.5 * (op.y0_m + op.y1_m);
          op.x0_m = Number((cx - 0.5 * nw).toFixed(3)); op.x1_m = Number((cx + 0.5 * nw).toFixed(3));
          op.y0_m = Number((cy - 0.5 * nl).toFixed(3)); op.y1_m = Number((cy + 0.5 * nl).toFixed(3));
          op.width_m = Number(nw.toFixed(2)); op.length_m = Number(nl.toFixed(2));
          op.bay_key = findBayKey(cx, cy, state);
          state.dirty = true;
          helpers.renderAll();
        };
        document.getElementById("insOpW").onchange = resizeOp;
        document.getElementById("insOpL").onchange = resizeOp;
        document.getElementById("btnApplyMove").onclick = () => {
          const dxM = (parseFloat(document.getElementById("insMoveX").value) || 0) / 1000.0;
          const dyM = (parseFloat(document.getElementById("insMoveY").value) || 0) / 1000.0;
          if (Math.abs(dxM) < 1e-4 && Math.abs(dyM) < 1e-4) return;
          helpers.pushUndo();
          op.x0_m = Number((op.x0_m + dxM).toFixed(3)); op.x1_m = Number((op.x1_m + dxM).toFixed(3));
          op.y0_m = Number((op.y0_m + dyM).toFixed(3)); op.y1_m = Number((op.y1_m + dyM).toFixed(3));
          op.bay_key = findBayKey(0.5 * (op.x0_m + op.x1_m), 0.5 * (op.y0_m + op.y1_m), state);
          state.dirty = true;
          helpers.renderAll();
        };
        document.getElementById("btnDelOp").onclick = () => {
          helpers.pushUndo();
          state.openings = state.openings.filter(o => o.id !== op.id);
          state.selectedId = null; state.selectedKind = null;
          state.dirty = true;
          helpers.renderAll();
        };
        return;
      }
    }

    const sel = (state.selectedKind === "panel") ? (state.panels || []).find(p => p.id === state.selectedId) : null;
    if (!sel) {
      const nPts = (state.slabPolyPts || []).length;
      const drawSlabHint = (!state.locked && !state.notDrawn && state.tool === "draw_slab")
        ? `<div class="ins-ok">📐 <b>Vẽ sàn 4 điểm (${nPts}/4 đỉnh):</b> Click lần lượt 4 góc đa giác (có OSNAP + F8 vuông góc). Chuột phải hoặc Esc để hủy.</div>
           <button class="btn" id="btnCancelDrawSlab">❌ Hủy vẽ sàn 4 điểm</button>`
        : "";
      const bcBtns = (!state.isGround && !state.locked && !state.notDrawn)
        ? `<div class="ins-title" style="margin-top:6px;font-size:11.2px;">🏢 Chọn nhanh 4 phía Ban công</div>
           <div class="ins-row">
             ${(state.panels || []).filter(p => p.kind === "balcony").map(bc => `<button class="btn bc-pick" data-id="${bc.id}">${bc.active ? "✅" : "➕"} ${bc.panel_tag}</button>`).join("")}
           </div>`
        : "";
      inspector.innerHTML = `
        <div class="ins-title">🟦 Thuộc tính Ô Sàn — ${state.storyLabel}</div>
        ${drawSlabHint}
        <div style="color:var(--muted);line-height:1.48;">
          • Click trực tiếp vào <b>bất kỳ ô sàn, ô con tách theo dầm hoặc ban công nào</b> để đổi <b>bề dày h(mm)</b>, <b>Công năng</b> hoặc bấm <b>🗑️ Xóa ô sàn</b> (phím <b>Delete</b>).<br><br>
          • Dùng <b>📐 Vẽ sàn 4 điểm</b> để vẽ thêm ô sàn bất kỳ (hỗ trợ OSNAP &amp; F8).<br><br>
          ${!state.isGround ? `• Chọn 4 phía Ban công để chỉnh <b>Vị trí đầu</b>, <b>Chiều dài BC</b>, bật/tắt <b>Dầm console</b> &amp; <b>Dầm môi</b> (tự đồng bộ sang Tab Dầm).<br><br>` : ""}
          • Bấm <b>🔒 Chốt bản vẽ ${state.storyLabel}</b> để đồng bộ SSOT sang Tab Dầm, Tab Sơ bộ toàn nhà, Tải trọng &amp; MEP.
        </div>
        ${bcBtns}
      `;
      const btnCancel = document.getElementById("btnCancelDrawSlab");
      if (btnCancel) {
        btnCancel.onclick = () => {
          state.slabPolyPts = []; state.slabPolyHover = null; state.tool = "select";
          helpers.renderAll();
        };
      }
      inspector.querySelectorAll(".bc-pick").forEach(btn => {
        btn.onclick = () => {
          state.selectedKind = "panel";
          state.selectedId = btn.getAttribute("data-id");
          helpers.renderAll();
        };
      });
      return;
    }

    const isBc = (sel.kind === "balcony");
    const isCustom = (sel.kind === "custom_slab");
    if (isBc) recomputeBalconyGeom(sel, state);
    const lShort = isBc ? Math.max(0.5, sel.cantilever_m || 1.0) : Math.min(Number(sel.lx_m || 1), Number(sel.ly_m || 1));
    const sw = evalSlabWarn(sel.h_mm, sel.rec_h_mm, lShort, isBc, state.isGround);
    const hOptsHtml = Array.from(new Set([...SLAB_H_OPTS, sel.h_mm])).sort((a, b) => a - b)
      .map(v => `<option value="${v}" ${v === sel.h_mm ? "selected" : ""}>${v} mm</option>`).join("");
    const modesPool = isCustom ? CUSTOM_MODES : (state.isGround ? GROUND_MODES : UPPER_MODES);
    const modeOptsHtml = modesPool.map(m => `<option value="${m}" ${m === sel.mode ? "selected" : ""}>${m}</option>`).join("");
    const fnList = Array.from(new Set([...(state.roomFunctionLabels || ["Phòng ngủ"]), sel.func_label].filter(Boolean)));
    const fnOptsHtml = fnList.map(f => `<option value="${f}" ${f === sel.func_label ? "selected" : ""}>${f}</option>`).join("");

    const titleTxt = isBc
      ? sel.panel_tag
      : (isCustom ? `Sàn 4 điểm ${sel.panel_tag}` : (`${sel.is_subpanel ? "Ô con" : "Ô"} ${sel.bay_key} — ${sel.panel_tag}`));

    let bcExtraHtml = "";
    if (isBc) {
      const hostL = Number(sel.bc_host_len_m || ((sel.bay_key === "BC-FRONT" || sel.bay_key === "BC-REAR") ? state.widthM : state.lengthM));
      const conBHtml = Array.from(new Set([...CONSOLE_B_OPTS, sel.console_b_mm])).sort((a, b) => a - b)
        .map(v => `<option value="${v}" ${v === sel.console_b_mm ? "selected" : ""}>b=${v}</option>`).join("");
      const conHHtml = Array.from(new Set([...CONSOLE_H_OPTS, sel.console_h_mm])).sort((a, b) => a - b)
        .map(v => `<option value="${v}" ${v === sel.console_h_mm ? "selected" : ""}>h=${v}</option>`).join("");
      const edBHtml = Array.from(new Set([...EDGE_B_OPTS, sel.edge_b_mm])).sort((a, b) => a - b)
        .map(v => `<option value="${v}" ${v === sel.edge_b_mm ? "selected" : ""}>b=${v}</option>`).join("");
      const edHHtml = Array.from(new Set([...EDGE_H_OPTS, sel.edge_h_mm])).sort((a, b) => a - b)
        .map(v => `<option value="${v}" ${v === sel.edge_h_mm ? "selected" : ""}>h=${v}</option>`).join("");
      const prevBeams = buildBalconyPreviewBeams(sel, state);
      const disCon = (dis || !sel.active || !sel.has_console_beams) ? "disabled" : "";
      const disEdge = (dis || !sel.active || !sel.has_edge_beam) ? "disabled" : "";
      bcExtraHtml = `
        <div class="ins-row">
          <label class="ins-field">Vị trí đầu (m)<input id="insBcStart" type="number" step="0.1" min="0.0" max="${Math.max(0, hostL - 0.4).toFixed(2)}" value="${Number(sel.bc_start_m || 0).toFixed(2)}" ${dis}/></label>
          <label class="ins-field">Chiều dài BC (m)<input id="insBcSpan" type="number" step="0.1" min="0.4" max="${hostL.toFixed(2)}" value="${Number(sel.bc_length_m || hostL).toFixed(2)}" ${dis}/></label>
        </div>
        <div class="ins-title" style="margin-top:2px;font-size:11px;">🏗️ Dầm ban công (đồng bộ Tab Dầm)</div>
        <label style="display:flex;align-items:center;gap:6px;font-weight:600;cursor:pointer;">
          <input id="insBcHasConsole" type="checkbox" ${sel.has_console_beams ? "checked" : ""} ${dis || (!sel.active ? "disabled" : "")}/>
          Dầm console vươn ra (màu cam)
        </label>
        <div class="ins-row">
          <label class="ins-field">b console (mm)<select id="insBcConB" ${disCon}>${conBHtml}</select></label>
          <label class="ins-field">h console (mm)<select id="insBcConH" ${disCon}>${conHHtml}</select></label>
        </div>
        <label style="display:flex;align-items:center;gap:6px;font-weight:600;cursor:pointer;">
          <input id="insBcHasEdge" type="checkbox" ${sel.has_edge_beam ? "checked" : ""} ${dis || (!sel.active ? "disabled" : "")}/>
          Dầm môi viền ngoài (màu tím)
        </label>
        <div class="ins-row">
          <label class="ins-field">b môi (mm)<select id="insBcEdgeB" ${disEdge}>${edBHtml}</select></label>
          <label class="ins-field">h môi (mm)<select id="insBcEdgeH" ${disEdge}>${edHHtml}</select></label>
        </div>
        <div style="font-size:10.2px;color:var(--muted);">Xem trước: <b>${prevBeams.length}</b> đoạn dầm BC sẽ tự cập nhật sang Tab 2. Dầm khi Chốt.</div>
      `;
    }

    const canDelete = (!state.locked && !state.notDrawn && (isCustom || sel.active));
    const delBtnLabel = isCustom ? "🗑️ Xóa ô sàn 4 điểm" : (isBc ? "🗑️ Xóa ô sàn (Tắt BC)" : "🗑️ Xóa ô sàn (→ Trống)");

    inspector.innerHTML = `
      <div class="ins-title">${titleTxt}</div>
      ${sel.active ? (sw.warn ? `<div class="ins-warn">${sw.msg}</div>` : `<div class="ins-ok">✅ ${sw.msg}</div>`) : `<div class="ins-warn planted">⬜ Đang để <b>TRỐNG / CHƯA BẬT</b> — tích chọn bên dưới để vẽ sàn.</div>`}

      ${!isCustom ? `
        <label style="display:flex;align-items:center;gap:6px;font-weight:700;cursor:pointer;">
          <input id="insSlAct" type="checkbox" ${sel.active ? "checked" : ""} ${dis}/>
          ${isBc ? "Bật vẽ Ban công phía này" : "Vẽ bản sàn ô này (bỏ tích = Trống)"}
        </label>
      ` : `
        <label class="ins-field">Tên ô sàn 4 điểm<input id="insCustomTag" type="text" value="${sel.panel_tag}" ${dis}/></label>
      `}

      ${isBc ? `
        <div class="ins-row">
          <label class="ins-field">Độ vươn BC (m)<input id="insBcLen" type="number" step="0.1" min="0.0" max="2.5" value="${Number(sel.cantilever_m || 0).toFixed(2)}" ${dis}/></label>
          <label class="ins-field">Bề dày h (mm)<select id="insSlH" ${dis}>${hOptsHtml}</select></label>
        </div>
        ${bcExtraHtml}
      ` : `
        <div class="ins-row">
          <label class="ins-field">Loại ô sàn<select id="insSlMode" ${dis}>${modeOptsHtml}</select></label>
          <label class="ins-field">Bề dày h (mm)<select id="insSlH" ${dis}>${hOptsHtml}</select></label>
        </div>
      `}

      <label class="ins-field">Công năng phòng (SSOT Tải trọng ↔ MEP)<select id="insSlFn" ${dis}>${fnOptsHtml}</select></label>

      <div style="font-size:10.5px;color:var(--muted);padding:5px 7px;border:1px solid var(--border);border-radius:5px;line-height:1.45;">
        Làm việc: <b>${sel.work_label}</b><br>
        Kích thước: <b>${Number(sel.lx_m || 0).toFixed(2)}×${Number(sel.ly_m || 0).toFixed(2)} m</b> (${Number(sel.area_m2 || 0).toFixed(2)} m²)<br>
        Sơ bộ TCVN: <b>h = ${sel.rec_h_mm} mm</b>
      </div>

      <button class="btn danger" id="btnDelSlab" ${canDelete ? "" : "disabled"}>${delBtnLabel}</button>
    `;

    if (state.locked || state.notDrawn) return;
    const elAct = document.getElementById("insSlAct");
    if (elAct) {
      elAct.onchange = e => {
        helpers.pushUndo();
        sel.active = Boolean(e.target.checked);
        if (isBc) {
          if (sel.active && (!sel.cantilever_m || sel.cantilever_m < 0.3)) sel.cantilever_m = 1.2;
          if (!sel.active) sel.cantilever_m = 0.0;
          recomputeBalconyGeom(sel, state);
        } else {
          sel.mode = sel.active ? (sel.mode === "Trống" ? "Sàn chính" : sel.mode) : "Trống";
        }
        state.dirty = true;
        helpers.renderAll();
      };
    }
    const elTag = document.getElementById("insCustomTag");
    if (elTag) {
      elTag.onchange = e => {
        helpers.pushUndo();
        sel.panel_tag = (e.target.value || "").trim() || sel.panel_tag;
        state.dirty = true;
        helpers.renderAll();
      };
    }
    document.getElementById("insSlH").onchange = e => {
      helpers.pushUndo(); sel.h_mm = Number(e.target.value); state.dirty = true; helpers.renderAll();
    };
    document.getElementById("insSlFn").onchange = e => {
      helpers.pushUndo(); sel.func_label = e.target.value; state.dirty = true; helpers.renderAll();
    };
    document.getElementById("btnDelSlab").onclick = () => {
      deleteSelectedSlabPanel(state, helpers);
    };

    if (isBc) {
      document.getElementById("insBcLen").onchange = e => {
        helpers.pushUndo();
        const v = Math.max(0.0, Math.min(2.5, parseFloat(e.target.value) || 0.0));
        sel.cantilever_m = v;
        sel.active = (v > 0.05);
        recomputeBalconyGeom(sel, state);
        state.dirty = true;
        helpers.renderAll();
      };
      document.getElementById("insBcStart").onchange = e => {
        helpers.pushUndo();
        const hostL = Number(sel.bc_host_len_m || 4.5);
        const s0 = Math.max(0.0, Math.min(Math.max(0.0, hostL - 0.4), parseFloat(e.target.value) || 0.0));
        sel.bc_start_m = Number(s0.toFixed(2));
        if (sel.bc_start_m + Number(sel.bc_length_m || hostL) > hostL) {
          sel.bc_length_m = Number(Math.max(0.4, hostL - sel.bc_start_m).toFixed(2));
        }
        recomputeBalconyGeom(sel, state);
        state.dirty = true;
        helpers.renderAll();
      };
      document.getElementById("insBcSpan").onchange = e => {
        helpers.pushUndo();
        const hostL = Number(sel.bc_host_len_m || 4.5);
        const maxL = Math.max(0.4, hostL - Number(sel.bc_start_m || 0.0));
        const bl = Math.max(0.4, Math.min(maxL, parseFloat(e.target.value) || maxL));
        sel.bc_length_m = Number(bl.toFixed(2));
        recomputeBalconyGeom(sel, state);
        state.dirty = true;
        helpers.renderAll();
      };
      document.getElementById("insBcHasConsole").onchange = e => {
        helpers.pushUndo();
        sel.has_console_beams = Boolean(e.target.checked);
        state.dirty = true;
        helpers.renderAll();
      };
      document.getElementById("insBcConB").onchange = e => {
        helpers.pushUndo();
        sel.console_b_mm = Number(e.target.value);
        state.dirty = true;
        helpers.renderAll();
      };
      document.getElementById("insBcConH").onchange = e => {
        helpers.pushUndo();
        sel.console_h_mm = Number(e.target.value);
        state.dirty = true;
        helpers.renderAll();
      };
      document.getElementById("insBcHasEdge").onchange = e => {
        helpers.pushUndo();
        sel.has_edge_beam = Boolean(e.target.checked);
        state.dirty = true;
        helpers.renderAll();
      };
      document.getElementById("insBcEdgeB").onchange = e => {
        helpers.pushUndo();
        sel.edge_b_mm = Number(e.target.value);
        state.dirty = true;
        helpers.renderAll();
      };
      document.getElementById("insBcEdgeH").onchange = e => {
        helpers.pushUndo();
        sel.edge_h_mm = Number(e.target.value);
        state.dirty = true;
        helpers.renderAll();
      };
    } else {
      document.getElementById("insSlMode").onchange = e => {
        helpers.pushUndo();
        sel.mode = e.target.value;
        sel.active = (sel.mode !== "Trống");
        state.dirty = true;
        helpers.renderAll();
      };
    }
  }

  window.StructSlabLayer = {
    evalSlabWarn,
    polygonAreaM2,
    createCustomSlabFromPoints,
    recomputeBalconyGeom,
    buildBalconyPreviewBeams,
    deleteSelectedSlabPanel,
    findBayKey,
    getSlabExtents,
    renderSlabsSVG,
    renderSlabInspector
  };
})();
