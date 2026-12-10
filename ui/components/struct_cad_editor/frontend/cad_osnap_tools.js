(function() {
  "use strict";

  const OSNAP_META = {
    int:  { color: "#facc15", label: "Giao trục (INT)" },
    end:  { color: "#22c55e", label: "Góc / Đầu mút (END)" },
    mid:  { color: "#38bdf8", label: "Trung điểm (MID)" },
    cen:  { color: "#e879f9", label: "Tâm (CEN)" },
    per:  { color: "#fb923c", label: "Vuông góc / Trục (PER)" },
    grid: { color: "#94a3b8", label: "Lưới (GRID)" }
  };

  function collectSnapCandidates(state, excludeId) {
    const pts = [];
    const gx = state.gridX || [0, state.widthM];
    const gy = state.gridY || [0, state.lengthM];
    const os = state.osnap || { int: true, end: true, mid: true, cen: true, per: true, grid: true };

    // 1. Giao trục (INT) & Trung điểm bước lưới (MID)
    if (os.int) {
      for (let i = 0; i < gx.length; i++) {
        for (let j = 0; j < gy.length; j++) {
          pts.push({ xM: gx[i], yM: gy[j], type: "int", prio: 1 });
        }
      }
    }
    if (os.mid) {
      for (let i = 0; i < gx.length - 1; i++) {
        const mx = 0.5 * (gx[i] + gx[i + 1]);
        for (let j = 0; j < gy.length; j++) pts.push({ xM: mx, yM: gy[j], type: "mid", prio: 3 });
      }
      for (let j = 0; j < gy.length - 1; j++) {
        const my = 0.5 * (gy[j] + gy[j + 1]);
        for (let i = 0; i < gx.length; i++) pts.push({ xM: gx[i], yM: my, type: "mid", prio: 3 });
      }
    }

    // 2. Cột & Bóng mờ (Tâm CEN, 4 Góc END, 4 Trung điểm cạnh MID)
    function pushBoxSnaps(x0, y0, x1, y1) {
      const cx = 0.5 * (x0 + x1), cy = 0.5 * (y0 + y1);
      if (os.cen) pts.push({ xM: cx, yM: cy, type: "cen", prio: 2 });
      if (os.end) {
        pts.push({ xM: x0, yM: y0, type: "end", prio: 2 });
        pts.push({ xM: x1, yM: y0, type: "end", prio: 2 });
        pts.push({ xM: x0, yM: y1, type: "end", prio: 2 });
        pts.push({ xM: x1, yM: y1, type: "end", prio: 2 });
      }
      if (os.mid) {
        pts.push({ xM: cx, yM: y0, type: "mid", prio: 3 });
        pts.push({ xM: cx, yM: y1, type: "mid", prio: 3 });
        pts.push({ xM: x0, yM: cy, type: "mid", prio: 3 });
        pts.push({ xM: x1, yM: cy, type: "mid", prio: 3 });
      }
    }

    if (state.mode === "columns") {
      (state.columns || []).forEach(c => {
        if (!c.active || c.id === excludeId) return;
        const g = window.StructColLayer.computeColGeom(c);
        pushBoxSnaps(g.x0, g.y0, g.x1, g.y1);
      });
      (state.ghostColumns || []).forEach(g => pushBoxSnaps(g.x0_m, g.y0_m, g.x1_m, g.y1_m));
    } else {
      (state.supportColumns || []).forEach(c => pushBoxSnaps(c.x0_m, c.y0_m, c.x1_m, c.y1_m));
    }

    // 3. Dầm (Đầu mút END, Trung điểm MID)
    const bmList = (state.mode === "beams") ? (state.beams || []) : (state.supportBeams || []);
    bmList.forEach(bm => {
      if (bm.active === false || bm.beam_id === excludeId) return;
      if (os.end) {
        pts.push({ xM: bm.x1_m, yM: bm.y1_m, type: "end", prio: 2 });
        pts.push({ xM: bm.x2_m, yM: bm.y2_m, type: "end", prio: 2 });
      }
      if (os.mid) {
        pts.push({ xM: 0.5 * (bm.x1_m + bm.x2_m), yM: 0.5 * (bm.y1_m + bm.y2_m), type: "mid", prio: 3 });
      }
    });

    // 4. Lỗ mở sàn (Tâm CEN, 4 Góc END)
    if (state.mode === "slabs") {
      (state.openings || []).forEach(op => {
        if (op.id === excludeId) return;
        pushBoxSnaps(op.x0_m, op.y0_m, op.x1_m, op.y1_m);
      });
    }

    return pts;
  }

  function computeOsnap(rawX, rawY, state, excludeId) {
    if (!state.showSnap) {
      return { xM: Number(rawX.toFixed(3)), yM: Number(rawY.toFixed(3)), type: null, label: "", snapped: false };
    }
    const os = state.osnap || { int: true, end: true, mid: true, cen: true, per: true, grid: true };
    const pxPerM = Math.max(12.0, (state.PX_M || 64.0) * Math.max(0.32, state.scale || 1.0));
    const tolM = Math.max(0.14, Math.min(0.45, 16.0 / pxPerM));

    const candidates = collectSnapCandidates(state, excludeId);
    let best = null;
    let bestScore = 1e9;
    for (let i = 0; i < candidates.length; i++) {
      const c = candidates[i];
      const d = Math.hypot(c.xM - rawX, c.yM - rawY);
      if (d <= tolM) {
        const score = d + (c.prio - 1) * 0.015;
        if (score < bestScore) {
          bestScore = score;
          best = c;
        }
      }
    }
    if (best) {
      return {
        xM: Number(best.xM.toFixed(3)),
        yM: Number(best.yM.toFixed(3)),
        type: best.type,
        label: (OSNAP_META[best.type] || {}).label || best.type,
        snapped: true
      };
    }

    // Bắt vuông góc / bám thân trục lưới hoặc thân dầm (PER)
    if (os.per) {
      const gx = state.gridX || [0, state.widthM];
      const gy = state.gridY || [0, state.lengthM];
      let perBest = null, perD = tolM * 0.85;
      for (const xLine of gx) {
        const d = Math.abs(rawX - xLine);
        if (d < perD) { perD = d; perBest = { xM: xLine, yM: rawY }; }
      }
      for (const yLine of gy) {
        const d = Math.abs(rawY - yLine);
        if (d < perD) { perD = d; perBest = { xM: rawX, yM: yLine }; }
      }
      const bmList = (state.mode === "beams") ? (state.beams || []) : (state.supportBeams || []);
      for (const bm of bmList) {
        if (bm.active === false || bm.beam_id === excludeId) continue;
        const dx = bm.x2_m - bm.x1_m, dy = bm.y2_m - bm.y1_m;
        const l2 = dx * dx + dy * dy;
        if (l2 < 1e-6) continue;
        const t = Math.max(0, Math.min(1, ((rawX - bm.x1_m) * dx + (rawY - bm.y1_m) * dy) / l2));
        const px = bm.x1_m + t * dx, py = bm.y1_m + t * dy;
        const d = Math.hypot(rawX - px, rawY - py);
        if (d < perD) { perD = d; perBest = { xM: px, yM: py }; }
      }
      if (perBest) {
        const stp = state.snapStepM || 0.10;
        let sx = perBest.xM, sy = perBest.yM;
        if (os.grid) {
          if (Math.abs(sx - rawX) < 1e-5) sx = Math.round(sx / stp) * stp;
          if (Math.abs(sy - rawY) < 1e-5) sy = Math.round(sy / stp) * stp;
        }
        return {
          xM: Number(sx.toFixed(3)),
          yM: Number(sy.toFixed(3)),
          type: "per",
          label: OSNAP_META.per.label,
          snapped: true
        };
      }
    }

    // Bắt theo bước lưới (GRID)
    if (os.grid) {
      const stp = state.snapStepM || 0.10;
      return {
        xM: Number((Math.round(rawX / stp) * stp).toFixed(3)),
        yM: Number((Math.round(rawY / stp) * stp).toFixed(3)),
        type: "grid",
        label: OSNAP_META.grid.label,
        snapped: true
      };
    }

    return { xM: Number(rawX.toFixed(3)), yM: Number(rawY.toFixed(3)), type: null, label: "", snapped: false };
  }

  function applyOrtho(basePt, targetPt, orthoOn) {
    if (!orthoOn || !basePt || !targetPt) return targetPt;
    const dx = targetPt.xM - basePt.xM;
    const dy = targetPt.yM - basePt.yM;
    if (Math.abs(dx) >= Math.abs(dy)) {
      return Object.assign({}, targetPt, { yM: Number(basePt.yM.toFixed(3)) });
    }
    return Object.assign({}, targetPt, { xM: Number(basePt.xM.toFixed(3)) });
  }

  function renderOsnapMarkerSVG(snap, worldToSvg, dark) {
    if (!snap || !snap.snapped || !snap.type || snap.type === "grid") return "";
    const p = worldToSvg(snap.xM, snap.yM);
    const meta = OSNAP_META[snap.type] || { color: "#facc15", label: snap.type };
    const c = meta.color;
    const pillBg = dark ? "rgba(8,15,28,0.92)" : "rgba(255,255,255,0.94)";
    let shape = "";
    if (snap.type === "int") {
      shape = `<line x1="${p.x - 7}" y1="${p.y - 7}" x2="${p.x + 7}" y2="${p.y + 7}" stroke="${c}" stroke-width="2.2"/>
               <line x1="${p.x + 7}" y1="${p.y - 7}" x2="${p.x - 7}" y2="${p.y + 7}" stroke="${c}" stroke-width="2.2"/>`;
    } else if (snap.type === "end") {
      shape = `<rect x="${p.x - 6}" y="${p.y - 6}" width="12" height="12" fill="none" stroke="${c}" stroke-width="2.2"/>`;
    } else if (snap.type === "mid") {
      shape = `<polygon points="${p.x},${p.y - 8} ${p.x - 7},${p.y + 6} ${p.x + 7},${p.y + 6}" fill="none" stroke="${c}" stroke-width="2.2"/>`;
    } else if (snap.type === "cen") {
      shape = `<circle cx="${p.x}" cy="${p.y}" r="7" fill="none" stroke="${c}" stroke-width="2.2"/>
               <circle cx="${p.x}" cy="${p.y}" r="2" fill="${c}"/>`;
    } else if (snap.type === "per") {
      shape = `<polyline points="${p.x - 7},${p.y + 5} ${p.x + 7},${p.y + 5}" fill="none" stroke="${c}" stroke-width="2"/>
               <line x1="${p.x}" y1="${p.y - 7}" x2="${p.x}" y2="${p.y + 5}" stroke="${c}" stroke-width="2"/>
               <rect x="${p.x}" y="${p.y}" width="5" height="5" fill="none" stroke="${c}" stroke-width="1.4"/>`;
    }
    const wLbl = meta.label.length * 4.9 + 12;
    return `<g pointer-events="none">
      ${shape}
      <rect x="${p.x + 10}" y="${p.y - 18}" width="${wLbl}" height="15" rx="3" fill="${pillBg}" stroke="${c}" stroke-width="0.9"/>
      <text x="${p.x + 10 + wLbl * 0.5}" y="${p.y - 7.5}" text-anchor="middle" fill="${c}" font-size="8.4" font-weight="700">${meta.label}</text>
    </g>`;
  }

  function renderTransformPreviewSVG(state, worldToSvg) {
    if (state.locked || (state.tool !== "move" && state.tool !== "copy")) return "";
    if (!state.xformBase || !state.xformHover) return "";
    const isCopy = (state.tool === "copy");
    const col = isCopy ? "#22c55e" : "#38bdf8";
    const pillBg = state.dark ? "rgba(8,15,28,0.92)" : "rgba(255,255,255,0.94)";
    const p0 = worldToSvg(state.xformBase.xM, state.xformBase.yM);
    const p1 = worldToSvg(state.xformHover.xM, state.xformHover.yM);
    const dxM = state.xformHover.xM - state.xformBase.xM;
    const dyM = state.xformHover.yM - state.xformBase.yM;
    const distMm = Math.round(Math.hypot(dxM, dyM) * 1000);
    const dxMm = Math.round(dxM * 1000), dyMm = Math.round(dyM * 1000);

    let ghost = "";
    if (state.mode === "columns") {
      const sel = (state.columns || []).find(c => c.id === state.selectedId && c.active);
      if (sel) {
        const g = window.StructColLayer.computeColGeom(sel);
        const gA = worldToSvg(g.x0 + dxM, g.y0 + dyM);
        const gB = worldToSvg(g.x1 + dxM, g.y1 + dyM);
        const rx = Math.min(gA.x, gB.x), ry = Math.min(gA.y, gB.y);
        const rw = Math.max(10, Math.abs(gB.x - gA.x)), rh = Math.max(10, Math.abs(gB.y - gA.y));
        ghost = `<rect x="${rx}" y="${ry}" width="${rw}" height="${rh}" fill="${col}" fill-opacity="0.28" stroke="${col}" stroke-width="2" stroke-dasharray="4 2"/>`;
      }
    } else if (state.mode === "beams") {
      const sel = (state.beams || []).find(b => b.beam_id === state.selectedId && b.active);
      if (sel) {
        const gA = worldToSvg(sel.x1_m + dxM, sel.y1_m + dyM);
        const gB = worldToSvg(sel.x2_m + dxM, sel.y2_m + dyM);
        ghost = `<line x1="${gA.x}" y1="${gA.y}" x2="${gB.x}" y2="${gB.y}" stroke="${col}" stroke-width="6" stroke-opacity="0.48" stroke-dasharray="6 3"/>`;
      }
    } else if (state.mode === "slabs" && state.selectedKind === "opening") {
      const sel = (state.openings || []).find(o => o.id === state.selectedId);
      if (sel) {
        const gA = worldToSvg(sel.x0_m + dxM, sel.y0_m + dyM);
        const gB = worldToSvg(sel.x1_m + dxM, sel.y1_m + dyM);
        const rx = Math.min(gA.x, gB.x), ry = Math.min(gA.y, gB.y);
        ghost = `<rect x="${rx}" y="${ry}" width="${Math.abs(gB.x - gA.x)}" height="${Math.abs(gB.y - gA.y)}" fill="${col}" fill-opacity="0.22" stroke="${col}" stroke-width="2" stroke-dasharray="4 2"/>`;
      }
    }

    const mx = 0.5 * (p0.x + p1.x), my = 0.5 * (p0.y + p1.y);
    const txt = `${isCopy ? "COPY" : "MOVE"} Δ(${dxMm >= 0 ? "+" : ""}${dxMm}, ${dyMm >= 0 ? "+" : ""}${dyMm}) • D=${distMm}mm`;
    const tw = txt.length * 4.8 + 14;
    return `<g pointer-events="none">
      ${ghost}
      <line x1="${p0.x}" y1="${p0.y}" x2="${p1.x}" y2="${p1.y}" stroke="${col}" stroke-width="1.8" stroke-dasharray="6 3"/>
      <circle cx="${p0.x}" cy="${p0.y}" r="4.5" fill="${col}" stroke="#fff" stroke-width="1.2"/>
      <circle cx="${p1.x}" cy="${p1.y}" r="4.5" fill="none" stroke="${col}" stroke-width="1.8"/>
      <rect x="${mx - tw * 0.5}" y="${my - 18}" width="${tw}" height="16" rx="4" fill="${pillBg}" stroke="${col}" stroke-width="1"/>
      <text x="${mx}" y="${my - 7}" text-anchor="middle" fill="${col}" font-size="8.6" font-weight="800">${txt}</text>
    </g>`;
  }

  function bindTouchHandlers(svg, state, api) {
    let pinch = null;
    let oneTouch = null;
    let lastTapTs = 0;

    function touchDist(t0, t1) {
      return Math.hypot(t1.clientX - t0.clientX, t1.clientY - t0.clientY);
    }
    function touchMid(t0, t1, rect) {
      return { x: 0.5 * (t0.clientX + t1.clientX) - rect.left, y: 0.5 * (t0.clientY + t1.clientY) - rect.top };
    }

    svg.addEventListener("touchstart", e => {
      if (!state.viewportUnlocked) return;
      e.preventDefault();
      const rect = svg.getBoundingClientRect();
      if (e.touches.length === 2) {
        oneTouch = null;
        const t0 = e.touches[0], t1 = e.touches[1];
        pinch = {
          dist: Math.max(10, touchDist(t0, t1)),
          mid: touchMid(t0, t1, rect),
          scale: state.scale,
          tx: state.tx,
          ty: state.ty
        };
        return;
      }
      if (e.touches.length === 1) {
        pinch = null;
        const t = e.touches[0];
        const now = Date.now();
        if (now - lastTapTs < 280 && state.tool === "select") {
          lastTapTs = 0;
          api.zoomFit();
          return;
        }
        lastTapTs = now;
        oneTouch = {
          startX: t.clientX,
          startY: t.clientY,
          tx: state.tx,
          ty: state.ty,
          moved: false,
          target: e.target
        };
        api.onSingleTouchStart(t, e.target);
      }
    }, { passive: false });

    svg.addEventListener("touchmove", e => {
      if (!state.viewportUnlocked) return;
      e.preventDefault();
      const rect = svg.getBoundingClientRect();
      if (e.touches.length === 2 && pinch) {
        const t0 = e.touches[0], t1 = e.touches[1];
        const newDist = Math.max(10, touchDist(t0, t1));
        const newMid = touchMid(t0, t1, rect);
        const factor = newDist / pinch.dist;
        const ns = Math.max(0.30, Math.min(8.0, pinch.scale * factor));
        const ratio = ns / pinch.scale;
        state.scale = ns;
        state.tx = newMid.x - (pinch.mid.x - pinch.tx) * ratio;
        state.ty = newMid.y - (pinch.mid.y - pinch.ty) * ratio;
        api.renderSVGOnly();
        return;
      }
      if (e.touches.length === 1 && oneTouch) {
        const t = e.touches[0];
        if (Math.hypot(t.clientX - oneTouch.startX, t.clientY - oneTouch.startY) > 6) {
          oneTouch.moved = true;
        }
        api.onSingleTouchMove(t, oneTouch);
      }
    }, { passive: false });

    svg.addEventListener("touchend", e => {
      if (!state.viewportUnlocked) return;
      if (e.touches.length < 2) pinch = null;
      if (e.touches.length === 0) {
        api.onSingleTouchEnd(oneTouch);
        oneTouch = null;
      }
    }, { passive: false });
  }

  window.CadOsnapTools = {
    OSNAP_META,
    computeOsnap,
    applyOrtho,
    renderOsnapMarkerSVG,
    renderTransformPreviewSVG,
    bindTouchHandlers
  };
})();
