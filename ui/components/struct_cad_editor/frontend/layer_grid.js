(function() {
  "use strict";

  function idxToAlpha(idx) {
    let n = Number(idx || 0);
    let out = "";
    do {
      out = String.fromCharCode(65 + (n % 26)) + out;
      n = Math.floor(n / 26) - 1;
    } while (n >= 0);
    return out;
  }

  function parseAxisId(id) {
    const s = String(id || "");
    if (s.startsWith("GX-")) {
      const idx = parseInt(s.slice(3), 10);
      if (Number.isFinite(idx)) return { dir: "X", idx };
    }
    if (s.startsWith("GY-")) {
      const idx = parseInt(s.slice(3), 10);
      if (Number.isFinite(idx)) return { dir: "Y", idx };
    }
    return null;
  }

  function recomputeGridMeta(state, keepDir, keepCoordM) {
    const cleanArr = (arr, fallback) => {
      let vals = (arr || []).map(v => Number(v)).filter(v => Number.isFinite(v));
      if (vals.length < 2) vals = fallback.slice();
      vals.sort((a, b) => a - b);
      const dedup = [vals[0]];
      for (let i = 1; i < vals.length; i++) {
        if (vals[i] - dedup[dedup.length - 1] >= 0.25) dedup.push(vals[i]);
      }
      if (dedup.length < 2) dedup.push(dedup[0] + 4.0);
      const base0 = dedup[0];
      return {
        shift: base0,
        coords: dedup.map(v => Number((v - base0).toFixed(3)))
      };
    };

    const rx = cleanArr(state.gridX, [0, 4.5]);
    const ry = cleanArr(state.gridY, [0, 4.0]);
    state.gridX = rx.coords;
    state.gridY = ry.coords;
    state.gridXLabels = state.gridX.map((_, i) => String(i + 1));
    state.gridYLabels = state.gridY.map((_, i) => idxToAlpha(i));
    state.widthM = Number((state.gridX[state.gridX.length - 1] || 4.5).toFixed(3));
    state.lengthM = Number((state.gridY[state.gridY.length - 1] || 4.0).toFixed(3));

    if (keepDir && Number.isFinite(keepCoordM)) {
      const target = Number((keepCoordM - (keepDir === "X" ? rx.shift : ry.shift)).toFixed(3));
      const list = (keepDir === "X") ? state.gridX : state.gridY;
      let bestI = 0, bestD = 1e9;
      list.forEach((v, i) => {
        const d = Math.abs(v - target);
        if (d < bestD) { bestD = d; bestI = i; }
      });
      state.selectedId = `${keepDir === "X" ? "GX" : "GY"}-${bestI}`;
    } else if (state.selectedId) {
      const p = parseAxisId(state.selectedId);
      if (!p || (p.dir === "X" && p.idx >= state.gridX.length) || (p.dir === "Y" && p.idx >= state.gridY.length)) {
        state.selectedId = null;
      }
    }
  }

  function resolveNewAxisSpec(state, pStart, pEnd) {
    const modeDir = String(state.gridAddDir || "auto");
    const dx = Math.abs((pEnd ? pEnd.xM : pStart.xM) - pStart.xM);
    const dy = Math.abs((pEnd ? pEnd.yM : pStart.yM) - pStart.yM);
    let dir;
    if (modeDir === "X" || modeDir === "Y") {
      dir = modeDir;
    } else {
      dir = (dy >= dx) ? "X" : "Y";
    }
    const coordM = Number((dir === "X" ? pStart.xM : pStart.yM).toFixed(3));
    return { dir, coordM };
  }

  function addGridAxisAt(state, dir, coordM, helpers) {
    const list = (dir === "X") ? state.gridX : state.gridY;
    if (list.some(v => Math.abs(v - coordM) < 0.25)) return false;
    helpers.pushUndo();
    if (dir === "X") state.gridX = state.gridX.concat([coordM]);
    else state.gridY = state.gridY.concat([coordM]);
    recomputeGridMeta(state, dir, coordM);
    state.dirty = true;
    return true;
  }

  function nearestAxisDist(arr, coordM) {
    let best = 0, bd = 1e9;
    (arr || []).forEach(v => {
      const d = Math.abs(v - coordM);
      if (d < bd) { bd = d; best = v; }
    });
    return { refCoord: best, deltaM: Number((coordM - best).toFixed(3)) };
  }

  function renderGridSVG(svg, state, worldToSvg) {
    const dark = state.dark;
    const gx = state.gridX || [0, state.widthM];
    const gy = state.gridY || [0, state.lengthM];
    const gxL = state.gridXLabels || gx.map((_, i) => String(i + 1));
    const gyL = state.gridYLabels || gy.map((_, i) => idxToAlpha(i));

    const ext = window.CadOsnapTools.computePlanExtents(state);
    const pMin = worldToSvg(ext.minX, ext.minY);
    const pMax = worldToSvg(ext.maxX, ext.maxY);
    const svgMinX = Math.min(pMin.x, pMax.x);
    const svgMaxX = Math.max(pMin.x, pMax.x);
    const svgMinY = Math.min(pMin.y, pMax.y);
    const svgMaxY = Math.max(pMin.y, pMax.y);

    const hasDims = Boolean(state.showDims);
    const bubbleOff = hasDims ? 100 : 38;
    const lineEndOff = bubbleOff - 14;
    const farOff = 24;

    const selParsed = parseAxisId(state.selectedId);
    const bayStroke = dark ? "rgba(56,189,248,0.22)" : "rgba(2,132,199,0.20)";
    const bayFill = dark ? "rgba(30,41,59,0.26)" : "rgba(226,232,240,0.34)";
    const bayTxt = dark ? "#94a3b8" : "#475569";
    const axisStroke = dark ? "#f87171" : "#dc2626";
    const axisSelStroke = "#38bdf8";
    const intCol = dark ? "#f87171" : "#dc2626";
    const pillBg = dark ? "rgba(8,15,28,0.92)" : "rgba(255,255,255,0.94)";

    let parts = [];
    parts.push(`<g transform="translate(${state.tx},${state.ty}) scale(${state.scale})">`);

    for (let ix = 0; ix < gx.length - 1; ix++) {
      for (let iy = 0; iy < gy.length - 1; iy++) {
        const a = worldToSvg(gx[ix], gy[iy]);
        const b = worldToSvg(gx[ix + 1], gy[iy + 1]);
        const rx = Math.min(a.x, b.x), ry = Math.min(a.y, b.y);
        const rw = Math.abs(b.x - a.x), rh = Math.abs(b.y - a.y);
        const spXmm = Math.round((gx[ix + 1] - gx[ix]) * 1000);
        const spYmm = Math.round((gy[iy + 1] - gy[iy]) * 1000);
        parts.push(`<rect x="${rx}" y="${ry}" width="${rw}" height="${rh}" fill="${bayFill}" stroke="${bayStroke}" stroke-width="0.8" pointer-events="none"/>`);
        if (rw >= 46 && rh >= 32) {
          const cx = rx + rw * 0.5, cy = ry + rh * 0.5;
          parts.push(`<text x="${cx}" y="${cy - 4}" text-anchor="middle" fill="${bayTxt}" font-size="9.2" font-weight="700" pointer-events="none">Ô (${gxL[ix]}–${gxL[ix + 1]}, ${gyL[iy]}–${gyL[iy + 1]})</text>`);
          parts.push(`<text x="${cx}" y="${cy + 9}" text-anchor="middle" fill="${bayTxt}" font-size="8.4" pointer-events="none">${spXmm} × ${spYmm} mm</text>`);
        }
      }
    }

    if (window.CadOsnapTools && window.CadOsnapTools.renderGridAnd3LayerDimsSVG) {
      parts.push(window.CadOsnapTools.renderGridAnd3LayerDimsSVG(state, worldToSvg));
    }

    gx.forEach((xM, i) => {
      const id = `GX-${i}`;
      const isSel = Boolean(selParsed && selParsed.dir === "X" && selParsed.idx === i);
      const col = isSel ? axisSelStroke : axisStroke;
      const sw = isSel ? 2.6 : 1.45;
      const p0 = worldToSvg(xM, 0);
      let x1, y1, x2, y2, bx, by;
      if (!state.landscape) {
        x1 = p0.x; y1 = svgMinY - farOff; x2 = p0.x; y2 = svgMaxY + lineEndOff;
        bx = p0.x; by = svgMaxY + bubbleOff;
      } else {
        x1 = svgMinX - lineEndOff; y1 = p0.y; x2 = svgMaxX + farOff; y2 = p0.y;
        bx = svgMinX - bubbleOff; by = p0.y;
      }
      parts.push(`<g class="grid-axis-node" data-id="${id}" style="cursor:${state.locked ? "pointer" : "move"};">`);
      parts.push(`<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="transparent" stroke-width="14"/>`);
      parts.push(`<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${col}" stroke-width="${sw}" stroke-dasharray="${isSel ? "none" : "10 4 2 4"}"/>`);
      parts.push(`<circle cx="${bx}" cy="${by}" r="14.5" fill="${isSel ? "#0284c7" : (dark ? "#1e293b" : "#ffffff")}" stroke="${col}" stroke-width="${isSel ? 2.4 : 1.7}"/>`);
      parts.push(`<text x="${bx}" y="${by + 4}" text-anchor="middle" fill="${isSel ? "#ffffff" : (dark ? "#f8fafc" : "#0f172a")}" font-size="11" font-weight="800">${gxL[i] || (i + 1)}</text>`);
      parts.push(`</g>`);
    });

    gy.forEach((yM, i) => {
      const id = `GY-${i}`;
      const isSel = Boolean(selParsed && selParsed.dir === "Y" && selParsed.idx === i);
      const col = isSel ? axisSelStroke : axisStroke;
      const sw = isSel ? 2.6 : 1.45;
      const p0 = worldToSvg(0, yM);
      let x1, y1, x2, y2, bx, by;
      if (!state.landscape) {
        x1 = svgMinX - lineEndOff; y1 = p0.y; x2 = svgMaxX + farOff; y2 = p0.y;
        bx = svgMinX - bubbleOff; by = p0.y;
      } else {
        x1 = p0.x; y1 = svgMinY - farOff; x2 = p0.x; y2 = svgMaxY + lineEndOff;
        bx = p0.x; by = svgMaxY + bubbleOff;
      }
      parts.push(`<g class="grid-axis-node" data-id="${id}" style="cursor:${state.locked ? "pointer" : "move"};">`);
      parts.push(`<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="transparent" stroke-width="14"/>`);
      parts.push(`<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${col}" stroke-width="${sw}" stroke-dasharray="${isSel ? "none" : "10 4 2 4"}"/>`);
      parts.push(`<circle cx="${bx}" cy="${by}" r="14.5" fill="${isSel ? "#0284c7" : (dark ? "#1e293b" : "#ffffff")}" stroke="${col}" stroke-width="${isSel ? 2.4 : 1.7}"/>`);
      parts.push(`<text x="${bx}" y="${by + 4}" text-anchor="middle" fill="${isSel ? "#ffffff" : (dark ? "#f8fafc" : "#0f172a")}" font-size="11" font-weight="800">${gyL[i] || idxToAlpha(i)}</text>`);
      parts.push(`</g>`);
    });

    parts.push(`<g pointer-events="none">`);
    gx.forEach(xM => {
      gy.forEach(yM => {
        const p = worldToSvg(xM, yM);
        parts.push(`<line x1="${p.x - 4}" y1="${p.y}" x2="${p.x + 4}" y2="${p.y}" stroke="${intCol}" stroke-width="1.2"/>`);
        parts.push(`<line x1="${p.x}" y1="${p.y - 4}" x2="${p.x}" y2="${p.y + 4}" stroke="${intCol}" stroke-width="1.2"/>`);
      });
    });
    parts.push(`</g>`);

    if (!state.locked && state.tool === "add" && state.gridDrawHover) {
      const pSt = state.gridDrawStart || state.gridDrawHover;
      const spec = resolveNewAxisSpec(state, pSt, state.gridDrawHover);
      const isX = (spec.dir === "X");
      const near = nearestAxisDist(isX ? gx : gy, spec.coordM);
      const deltaMm = Math.round(near.deltaM * 1000);
      const pRef = isX ? worldToSvg(spec.coordM, 0) : worldToSvg(0, spec.coordM);
      let x1, y1, x2, y2, lx, ly;
      if ((isX && !state.landscape) || (!isX && state.landscape)) {
        x1 = pRef.x; y1 = svgMinY - farOff; x2 = pRef.x; y2 = svgMaxY + lineEndOff;
        lx = pRef.x; ly = svgMinY - farOff - 10;
      } else {
        x1 = svgMinX - lineEndOff; y1 = pRef.y; x2 = svgMaxX + farOff; y2 = pRef.y;
        lx = svgMaxX + farOff + 52; ly = pRef.y + 3;
      }
      const lbl = `➕ Trục ${isX ? "X" : "Y"} mới • ${isX ? "X" : "Y"}=${Math.round(spec.coordM * 1000)}mm (Δ=${deltaMm >= 0 ? "+" : ""}${deltaMm}mm)`;
      const tw = lbl.length * 4.8 + 14;
      parts.push(`<g pointer-events="none">`);
      parts.push(`<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="#22c55e" stroke-width="2.2" stroke-dasharray="6 3"/>`);
      parts.push(`<rect x="${lx - tw * 0.5}" y="${ly - 12}" width="${tw}" height="16" rx="4" fill="${pillBg}" stroke="#22c55e" stroke-width="1"/>`);
      parts.push(`<text x="${lx}" y="${ly - 1}" text-anchor="middle" fill="#22c55e" font-size="8.6" font-weight="800">${lbl}</text>`);
      parts.push(`</g>`);
    }

    if (window.CadOsnapTools) {
      parts.push(window.CadOsnapTools.renderUserDimsSVG(state, worldToSvg));
      parts.push(window.CadOsnapTools.renderTransformPreviewSVG(state, worldToSvg));
      parts.push(window.CadOsnapTools.renderOsnapMarkerSVG(state.activeSnap, worldToSvg, dark));
    }
    if (window.CadAutoCadPro) {
      parts.push(window.CadAutoCadPro.renderProOverlaySVG(state, worldToSvg));
    }

    parts.push(`</g>`);
    svg.innerHTML = parts.join("");

    const nInt = gx.length * gy.length;
    const areaM2 = Number((state.widthM * state.lengthM).toFixed(2));
    return { nAxesX: gx.length, nAxesY: gy.length, nInt, areaM2 };
  }

  function renderGridTransformGhost(state, worldToSvg, dxM, dyM, col) {
    const p = parseAxisId(state.selectedId);
    if (!p) return "";
    const gx = state.gridX || [0, state.widthM];
    const gy = state.gridY || [0, state.lengthM];
    const ext = window.CadOsnapTools.computePlanExtents(state);
    const pMin = worldToSvg(ext.minX, ext.minY);
    const pMax = worldToSvg(ext.maxX, ext.maxY);
    const svgMinX = Math.min(pMin.x, pMax.x), svgMaxX = Math.max(pMin.x, pMax.x);
    const svgMinY = Math.min(pMin.y, pMax.y), svgMaxY = Math.max(pMin.y, pMax.y);
    const pad = 60;
    if (p.dir === "X" && p.idx < gx.length) {
      const targetX = gx[p.idx] + dxM;
      const pr = worldToSvg(targetX, 0);
      return (!state.landscape)
        ? `<line x1="${pr.x}" y1="${svgMinY - 24}" x2="${pr.x}" y2="${svgMaxY + pad}" stroke="${col}" stroke-width="2.4" stroke-dasharray="6 3"/>`
        : `<line x1="${svgMinX - pad}" y1="${pr.y}" x2="${svgMaxX + 24}" y2="${pr.y}" stroke="${col}" stroke-width="2.4" stroke-dasharray="6 3"/>`;
    }
    if (p.dir === "Y" && p.idx < gy.length) {
      const targetY = gy[p.idx] + dyM;
      const pr = worldToSvg(0, targetY);
      return (!state.landscape)
        ? `<line x1="${svgMinX - pad}" y1="${pr.y}" x2="${svgMaxX + 24}" y2="${pr.y}" stroke="${col}" stroke-width="2.4" stroke-dasharray="6 3"/>`
        : `<line x1="${pr.x}" y1="${svgMinY - 24}" x2="${pr.x}" y2="${svgMaxY + pad}" stroke="${col}" stroke-width="2.4" stroke-dasharray="6 3"/>`;
    }
    return "";
  }

  function applyGridTransform(modeTool, dxM, dyM, state, helpers) {
    const p = parseAxisId(state.selectedId);
    if (!p) return false;
    const isCopy = (modeTool === "copy");
    const delta = (p.dir === "X") ? dxM : dyM;
    if (Math.abs(delta) < 0.01) return false;
    const arr = (p.dir === "X") ? state.gridX : state.gridY;
    if (p.idx < 0 || p.idx >= arr.length) return false;
    const nextCoord = Number((arr[p.idx] + delta).toFixed(3));
    if (arr.some((v, idx) => (isCopy || idx !== p.idx) && Math.abs(v - nextCoord) < 0.25)) return false;

    helpers.pushUndo();
    if (isCopy) {
      if (p.dir === "X") state.gridX = state.gridX.concat([nextCoord]);
      else state.gridY = state.gridY.concat([nextCoord]);
    } else {
      if (p.dir === "X") state.gridX[p.idx] = nextCoord;
      else state.gridY[p.idx] = nextCoord;
    }
    recomputeGridMeta(state, p.dir, nextCoord);
    state.dirty = true;
    return true;
  }

  function deleteSelectedGridAxis(state, helpers) {
    const p = parseAxisId(state.selectedId);
    if (!p) return false;
    if (p.dir === "X" && state.gridX.length <= 2) return false;
    if (p.dir === "Y" && state.gridY.length <= 2) return false;
    helpers.pushUndo();
    if (p.dir === "X") state.gridX.splice(p.idx, 1);
    else state.gridY.splice(p.idx, 1);
    state.selectedId = null;
    recomputeGridMeta(state);
    state.dirty = true;
    helpers.renderAll();
    return true;
  }

  function handleGridAddClick(state, wPt, snapWorld, shiftKey, helpers) {
    let sn = snapWorld(wPt.xM, wPt.yM, null);
    if (!state.gridDrawStart) {
      state.gridDrawStart = { xM: sn.xM, yM: sn.yM };
      state.gridDrawHover = { xM: sn.xM, yM: sn.yM };
      helpers.renderAll();
      return;
    }
    if (state.ortho || shiftKey) sn = window.CadOsnapTools.applyOrtho(state.gridDrawStart, sn, true);
    const spec = resolveNewAxisSpec(state, state.gridDrawStart, sn);
    addGridAxisAt(state, spec.dir, spec.coordM, helpers);
    state.gridDrawStart = null;
    state.gridDrawHover = null;
    state.dynInput = "";
    helpers.renderAll();
  }

  function commitGridAxisFromDynamic(state, vec, helpers) {
    if (!state.gridDrawStart || !vec) return;
    const modeDir = String(state.gridAddDir || "auto");
    let dir = modeDir;
    if (dir !== "X" && dir !== "Y") {
      dir = (Math.abs(vec.dxM) >= Math.abs(vec.dyM)) ? "X" : "Y";
    }
    const coordM = Number(((dir === "X") ? (state.gridDrawStart.xM + vec.dxM) : (state.gridDrawStart.yM + vec.dyM)).toFixed(3));
    addGridAxisAt(state, dir, coordM, helpers);
    state.gridDrawStart = null;
    state.gridDrawHover = null;
    state.dynInput = "";
    helpers.renderAll();
  }

  function handleGridSelectClick(state, wPt, targetEl, helpers) {
    const axG = targetEl.closest && targetEl.closest(".grid-axis-node");
    if (axG) {
      const aid = axG.getAttribute("data-id");
      state.selectedId = aid;
      state.selectedKind = "grid_axis";
      if (!state.locked) {
        const p = parseAxisId(aid);
        if (p) {
          helpers.pushUndo();
          state.draggingId = aid;
          state.dragStartWorld = wPt;
          state.dragOrig = { dir: p.dir, idx: p.idx, coord: (p.dir === "X" ? state.gridX[p.idx] : state.gridY[p.idx]) };
        }
      }
      helpers.renderAll();
      return;
    }
    state.selectedId = null;
    state.selectedKind = null;
    if (helpers.startPan) helpers.startPan();
    helpers.renderAll();
  }

  function handleGridHover(state, wPt, snapWorld, shiftKey, renderSVGOnly) {
    if (!state.locked && state.tool === "add") {
      let sn = snapWorld(wPt.xM, wPt.yM, null);
      if (state.gridDrawStart && (state.ortho || shiftKey) && window.CadOsnapTools) {
        sn = window.CadOsnapTools.applyOrtho(state.gridDrawStart, sn, true);
      }
      state.gridDrawHover = { xM: sn.xM, yM: sn.yM };
      renderSVGOnly();
      return true;
    }
    if (!state.locked && state.draggingId && state.dragOrig) {
      const d = state.dragOrig;
      const step = state.snapStepM || 0.10;
      const rawDelta = (d.dir === "X") ? (wPt.xM - state.dragStartWorld.xM) : (wPt.yM - state.dragStartWorld.yM);
      const nextC = Number((Math.round((d.coord + rawDelta) / step) * step).toFixed(3));
      const arr = (d.dir === "X") ? state.gridX : state.gridY;
      if (!arr.some((v, i) => i !== d.idx && Math.abs(v - nextC) < 0.30)) {
        arr[d.idx] = nextC;
        state.dirty = true;
        renderSVGOnly();
      }
      return true;
    }
    return false;
  }

  function finishGridDrag(state, renderAll) {
    if (state.draggingId && state.dragOrig) {
      const d = state.dragOrig;
      const curC = (d.dir === "X") ? state.gridX[d.idx] : state.gridY[d.idx];
      state.draggingId = null;
      state.dragOrig = null;
      recomputeGridMeta(state, d.dir, curC);
      renderAll();
    }
  }

  function renderGridInspector(inspector, state, helpers) {
    const gx = state.gridX || [0, 4.5];
    const gy = state.gridY || [0, 4.0];
    const gxL = state.gridXLabels || gx.map((_, i) => String(i + 1));
    const gyL = state.gridYLabels || gy.map((_, i) => idxToAlpha(i));
    const dis = state.locked ? "disabled" : "";
    const p = parseAxisId(state.selectedId);

    if (!p) {
      const spX = [];
      for (let i = 0; i < gx.length - 1; i++) spX.push(`${Math.round((gx[i + 1] - gx[i]) * 1000)}`);
      const spY = [];
      for (let i = 0; i < gy.length - 1; i++) spY.push(`${Math.round((gy[i + 1] - gy[i]) * 1000)}`);
      const areaM2 = (state.widthM * state.lengthM).toFixed(2);
      inspector.innerHTML = `
        <div class="ins-title">📐 Hệ lưới trục chuẩn X–Y</div>
        <div class="ins-ok">✅ Tổng phủ bì: <b>${Math.round(state.widthM * 1000)} × ${Math.round(state.lengthM * 1000)} mm</b> (${areaM2} m²)<br>Giao trục lưới: <b>${gx.length * gy.length} điểm</b> (${gx.length} trục X × ${gy.length} trục Y)</div>

        <div style="font-size:10.5px;padding:6px 8px;border:1px solid var(--border);border-radius:6px;line-height:1.5;">
          <div><b>Nhịp phương X (mặt tiền):</b> ${spX.join(" + ")} mm</div>
          <div><b>Nhịp phương Y (chiều sâu):</b> ${spY.join(" + ")} mm</div>
        </div>

        <div class="ins-title" style="font-size:11.2px;">➕ Thêm nhanh trục cuối lưới</div>
        <div class="ins-row">
          <label class="ins-field">Khoảng nhịp mới (mm)<input id="inpQuickSpanMm" type="number" step="100" min="500" max="12000" value="4000" ${dis}/></label>
        </div>
        <div class="ins-row">
          <button class="btn" id="btnAddAxisXEnd" ${dis}>➕ Thêm trục X (${gx.length + 1})</button>
          <button class="btn" id="btnAddAxisYEnd" ${dis}>➕ Thêm trục Y (${idxToAlpha(gy.length)})</button>
        </div>

        <div style="font-size:10.2px;color:var(--muted);line-height:1.45;">
          • Bấm <b>➕ Vẽ trục</b> rồi kéo 2 điểm trực tiếp trên bản vẽ để thêm trục X/Y mới.<br>
          • Click chọn 1 trục → kéo chuột hoặc nhấn <b>M+Enter</b> (Move) / <b>C+Enter</b> (Copy) → chọn điểm → rê hướng → gõ khoảng cách (mm) + <b>Enter</b>.<br>
          • Nhấn <b>🔒 Chốt bản vẽ</b> để đồng bộ lưới trục sang toàn bộ các bước tính.
        </div>
      `;
      if (state.locked) return;
      document.getElementById("btnAddAxisXEnd").onclick = () => {
        const spM = Math.max(0.5, (parseFloat(document.getElementById("inpQuickSpanMm").value) || 4000) / 1000.0);
        addGridAxisAt(state, "X", Number((gx[gx.length - 1] + spM).toFixed(3)), helpers);
        helpers.renderAll();
      };
      document.getElementById("btnAddAxisYEnd").onclick = () => {
        const spM = Math.max(0.5, (parseFloat(document.getElementById("inpQuickSpanMm").value) || 4000) / 1000.0);
        addGridAxisAt(state, "Y", Number((gy[gy.length - 1] + spM).toFixed(3)), helpers);
        helpers.renderAll();
      };
      return;
    }

    const isX = (p.dir === "X");
    const arr = isX ? gx : gy;
    const lbls = isX ? gxL : gyL;
    const curVal = arr[p.idx];
    const lbl = lbls[p.idx] || (isX ? String(p.idx + 1) : idxToAlpha(p.idx));
    const prevSpanMm = (p.idx > 0) ? Math.round((curVal - arr[p.idx - 1]) * 1000) : null;
    const nextSpanMm = (p.idx < arr.length - 1) ? Math.round((arr[p.idx + 1] - curVal) * 1000) : null;
    const canDel = (!state.locked && arr.length > 2);

    inspector.innerHTML = `
      <div class="ins-title">📐 Trục ${lbl} — Phương ${isX ? "X (Mặt tiền)" : "Y (Chiều sâu)"}</div>
      <div class="ins-ok">
        Tọa độ từ gốc: <b>${Math.round(curVal * 1000)} mm</b> (${curVal.toFixed(3)} m)<br>
        ${prevSpanMm !== null ? `Nhịp trước (${lbls[p.idx - 1]}–${lbl}): <b>${prevSpanMm} mm</b>` : "Đây là trục đầu tiên (gốc 0)"}<br>
        ${nextSpanMm !== null ? `Nhịp sau (${lbl}–${lbls[p.idx + 1]}): <b>${nextSpanMm} mm</b>` : "Đây là trục cuối cùng"}
      </div>

      ${prevSpanMm !== null ? `
      <div class="ins-row">
        <label class="ins-field">Đổi nhịp ${lbls[p.idx - 1]}–${lbl} (mm)<input id="inpPrevSpanMm" type="number" step="100" min="500" max="15000" value="${prevSpanMm}" ${dis}/></label>
        <button class="btn active" id="btnApplyPrevSpan" style="align-self:flex-end;" ${dis}>✓ Áp dụng</button>
      </div>` : ""}

      <div class="ins-title" style="font-size:11.2px;">↔️ Move (M+Enter) / 📋 Copy (C+Enter)</div>
      <div style="font-size:10px;color:var(--muted);line-height:1.35;">Nhấn <b>M+Enter</b> hoặc <b>C+Enter</b> → click điểm gốc → rê chuột về hướng muốn đi → gõ khoảng cách (mm) + <b>Enter</b>.</div>
      <div class="ins-row">
        <label class="ins-field">Khoảng cách Δ (mm)<input id="inpAxisDeltaMm" type="number" step="100" value="4000" ${dis}/></label>
      </div>
      <div class="ins-row">
        <button class="btn" id="btnMoveAxisDelta" ${dis}>↔️ Move trục</button>
        <button class="btn" id="btnCopyAxisDelta" ${dis}>📋 Copy trục</button>
      </div>

      <div class="ins-row" style="margin-top:4px;">
        <button class="btn danger" id="btnDelAxis" ${canDel ? "" : "disabled"}>🗑️ Xóa trục ${lbl}</button>
      </div>
    `;

    if (state.locked) return;
    const btnPrev = document.getElementById("btnApplyPrevSpan");
    if (btnPrev) {
      btnPrev.onclick = () => {
        const spM = Math.max(0.5, Math.min(15.0, (parseFloat(document.getElementById("inpPrevSpanMm").value) || prevSpanMm) / 1000.0));
        const delta = (arr[p.idx - 1] + spM) - arr[p.idx];
        if (Math.abs(delta) < 1e-4) return;
        helpers.pushUndo();
        for (let k = p.idx; k < arr.length; k++) arr[k] = Number((arr[k] + delta).toFixed(3));
        recomputeGridMeta(state, p.dir, arr[p.idx]);
        state.dirty = true;
        helpers.renderAll();
      };
    }
    document.getElementById("btnMoveAxisDelta").onclick = () => {
      const dM = (parseFloat(document.getElementById("inpAxisDeltaMm").value) || 0) / 1000.0;
      applyGridTransform("move", isX ? dM : 0, isX ? 0 : dM, state, helpers);
      helpers.renderAll();
    };
    document.getElementById("btnCopyAxisDelta").onclick = () => {
      const dM = (parseFloat(document.getElementById("inpAxisDeltaMm").value) || 0) / 1000.0;
      applyGridTransform("copy", isX ? dM : 0, isX ? 0 : dM, state, helpers);
      helpers.renderAll();
    };
    if (canDel) {
      document.getElementById("btnDelAxis").onclick = () => deleteSelectedGridAxis(state, helpers);
    }
  }

  window.StructGridLayer = {
    parseAxisId,
    recomputeGridMeta,
    renderGridSVG,
    renderGridTransformGhost,
    applyGridTransform,
    deleteSelectedGridAxis,
    handleGridAddClick,
    commitGridAxisFromDynamic,
    handleGridSelectClick,
    handleGridHover,
    finishGridDrag,
    renderGridInspector
  };
})();
