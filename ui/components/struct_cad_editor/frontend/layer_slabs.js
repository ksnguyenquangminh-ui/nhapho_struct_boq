(function() {
  "use strict";

  const SLAB_H_OPTS = [80, 90, 100, 110, 120, 130, 140, 150, 160, 180, 200, 220, 250];
  const UPPER_MODES = ["Sàn chính", "Sân thượng", "Cầu thang", "Trống"];
  const GROUND_MODES = ["Sàn chính", "Cầu thang", "Trống"];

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

  function recomputeBalconyGeom(p, state) {
    if (p.kind !== "balcony") return;
    const v = p.active ? Math.max(0.3, Math.min(2.5, Number(p.cantilever_m || 1.0))) : 0.0;
    p.cantilever_m = Number(v.toFixed(2));
    const W = state.widthM, L = state.lengthM;
    if (p.bay_key === "BC-FRONT") { p.x0_m = 0; p.y0_m = -v; p.x1_m = W; p.y1_m = 0; }
    else if (p.bay_key === "BC-REAR") { p.x0_m = 0; p.y0_m = L; p.x1_m = W; p.y1_m = L + v; }
    else if (p.bay_key === "BC-LEFT") { p.x0_m = -v; p.y0_m = 0; p.x1_m = 0; p.y1_m = L; }
    else if (p.bay_key === "BC-RIGHT") { p.x0_m = W; p.y0_m = 0; p.x1_m = W + v; p.y1_m = L; }
    p.lx_m = Number(Math.abs(p.x1_m - p.x0_m).toFixed(2));
    p.ly_m = Number(Math.abs(p.y1_m - p.y0_m).toFixed(2));
    p.area_m2 = Number((p.lx_m * p.ly_m).toFixed(2));
    const spanC = Math.max(0.5, v || 1.0);
    p.rec_h_mm = Math.max(100, Math.min(220, Math.ceil((spanC * 1000.0 / 10.0) / 10.0) * 10));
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
      minX = Math.min(minX, p.x0_m);
      maxX = Math.max(maxX, p.x1_m);
      minY = Math.min(minY, p.y0_m);
      maxY = Math.max(maxY, p.y1_m);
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

    // 2. Vẽ các Ô sàn & Ban công 4 phía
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

      const pA = worldToSvg(p.x0_m, p.y0_m), pB = worldToSvg(p.x1_m, p.y1_m);
      const rx = Math.min(pA.x, pB.x), ry = Math.min(pA.y, pB.y);
      const rw = Math.max(12, Math.abs(pB.x - pA.x)), rh = Math.max(12, Math.abs(pB.y - pA.y));
      const cx = rx + rw * 0.5, cy = ry + rh * 0.5;

      if (!p.active || p.mode === "Trống") {
        parts.push(`<g class="slab-node" data-id="${p.id}" style="cursor:pointer;">
          <rect x="${rx + 2}" y="${ry + 2}" width="${rw - 4}" height="${rh - 4}" fill="url(#voidHatch)" stroke="${isSel ? '#38bdf8' : '#64748b'}" stroke-width="${isSel ? 2.2 : 1.1}" stroke-dasharray="5 3"/>
          <line x1="${rx + 4}" y1="${ry + 4}" x2="${rx + rw - 4}" y2="${ry + rh - 4}" stroke="rgba(248,113,113,0.40)" stroke-width="1.1"/>
          <line x1="${rx + rw - 4}" y1="${ry + 4}" x2="${rx + 4}" y2="${ry + rh - 4}" stroke="rgba(248,113,113,0.40)" stroke-width="1.1"/>
          <rect x="${cx - 40}" y="${cy - 10}" width="80" height="20" rx="4" fill="${pillBg}" stroke="${isSel ? '#38bdf8' : '#ef4444'}" stroke-width="0.8"/>
          <text x="${cx}" y="${cy + 3}" text-anchor="middle" fill="#f87171" font-size="8.8" font-weight="700">Ô ${p.bay_key} — TRỐNG</text>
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

      // Ký hiệu phương chịu lực của bản sàn (2 phương / 1 phương X / 1 phương Y / Console)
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
      const lbl2 = sw.warn ? `⚠ < SB (${p.rec_h_mm}mm)` : `${p.func_label} (${p.area_m2.toFixed(1)}m²)`;
      const boxW = Math.min(rw - 8, Math.max(lbl1.length * 5.0 + 12, lbl2.length * 4.5 + 12, 86));

      parts.push(`<g class="slab-node" data-id="${p.id}" style="cursor:pointer;">
        <rect x="${rx + 2}" y="${ry + 2}" width="${rw - 4}" height="${rh - 4}" fill="${fillCol}" stroke="${isSel ? '#38bdf8' : strokeCol}" stroke-width="${isSel ? 2.8 : 1.3}"/>
        ${dirArrows}
        <rect x="${cx - boxW * 0.5}" y="${cy - 14}" width="${boxW}" height="27" rx="4" fill="${pillBg}" stroke="${isSel ? '#38bdf8' : (sw.warn ? '#ef4444' : 'none')}" stroke-width="0.9"/>
        <text x="${cx}" y="${cy - 2}" text-anchor="middle" fill="${txtCol}" font-size="8.6" font-weight="700">${lbl1}</text>
        <text x="${cx}" y="${cy + 9.5}" text-anchor="middle" fill="${sw.warn ? '#f87171' : subCol}" font-size="7.8" font-weight="${sw.warn ? '800' : '600'}">${lbl2}</text>
      </g>`);
    });

    // 3. Nền Dầm & Cột đỡ (toggleable via btnGhost)
    if (state.showGhost) {
      (state.supportBeams || []).forEach(bm => {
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

      // Auto-Dim tới 2 trục gần nhất khi chọn hoặc bật Dim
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
    const dis = state.locked ? "disabled" : "";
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
        if (state.locked) return;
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
      const bcBtns = (!state.isGround && !state.locked)
        ? `<div class="ins-title" style="margin-top:6px;font-size:11.2px;">🏢 Chọn nhanh 4 phía Ban công</div>
           <div class="ins-row">
             ${(state.panels || []).filter(p => p.kind === "balcony").map(bc => `<button class="btn bc-pick" data-id="${bc.id}">${bc.active ? "✅" : "➕"} ${bc.panel_tag}</button>`).join("")}
           </div>`
        : "";
      inspector.innerHTML = `
        <div class="ins-title">🟦 Thuộc tính Ô Sàn — ${state.storyLabel}</div>
        <div style="color:var(--muted);line-height:1.48;">
          • Click trực tiếp vào <b>bất kỳ ô sàn hoặc ban công nào</b> để đổi <b>bề dày h(mm)</b>, <b>Công năng phòng</b>, <b>Loại ô</b> hoặc bật/tắt <b>Ô Trống</b>.<br><br>
          ${!state.isGround ? `• Chọn <b>🕳️ Vẽ lỗ mở</b> rồi click lên ô sàn để tạo lỗ mở Giếng trời / Hộp kỹ thuật (tự tính trừ diện tích &amp; gia cường mép 2Ø12).<br><br>` : ""}
          • Sau khi chỉnh xong, bấm <b>🔒 Chốt bản vẽ ${state.storyLabel}</b> để tạo Bảng sơ bộ sàn thực tế và đồng bộ sang Tab Sơ bộ toàn nhà.
        </div>
        ${bcBtns}
      `;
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
    const lShort = isBc ? Math.max(0.5, sel.cantilever_m || 1.0) : Math.min(sel.lx_m, sel.ly_m);
    const sw = evalSlabWarn(sel.h_mm, sel.rec_h_mm, lShort, isBc, state.isGround);
    const hOptsHtml = Array.from(new Set([...SLAB_H_OPTS, sel.h_mm])).sort((a, b) => a - b)
      .map(v => `<option value="${v}" ${v === sel.h_mm ? "selected" : ""}>${v} mm</option>`).join("");
    const modesPool = state.isGround ? GROUND_MODES : UPPER_MODES;
    const modeOptsHtml = modesPool.map(m => `<option value="${m}" ${m === sel.mode ? "selected" : ""}>${m}</option>`).join("");
    const fnOptsHtml = (state.roomFunctionLabels || ["Phòng ngủ"]).map(f => `<option value="${f}" ${f === sel.func_label ? "selected" : ""}>${f}</option>`).join("");

    inspector.innerHTML = `
      <div class="ins-title">${isBc ? sel.panel_tag : ("Ô " + sel.bay_key + " — " + sel.panel_tag)}</div>
      ${sel.active ? (sw.warn ? `<div class="ins-warn">${sw.msg}</div>` : `<div class="ins-ok">✅ ${sw.msg}</div>`) : `<div class="ins-warn planted">⬜ Đang để <b>TRỐNG / CHƯA BẬT</b> — tích chọn bên dưới để vẽ sàn.</div>`}

      <label style="display:flex;align-items:center;gap:6px;font-weight:700;cursor:pointer;">
        <input id="insSlAct" type="checkbox" ${sel.active ? "checked" : ""} ${dis}/>
        ${isBc ? "Bật vẽ Ban công phía này" : "Vẽ bản sàn ô này (bỏ tích = Trống)"}
      </label>

      ${isBc ? `
        <div class="ins-row">
          <label class="ins-field">Độ vươn BC (m)<input id="insBcLen" type="number" step="0.1" min="0.0" max="2.5" value="${Number(sel.cantilever_m || 0).toFixed(2)}" ${dis}/></label>
          <label class="ins-field">Bề dày h (mm)<select id="insSlH" ${dis}>${hOptsHtml}</select></label>
        </div>
      ` : `
        <div class="ins-row">
          <label class="ins-field">Loại ô sàn<select id="insSlMode" ${dis}>${modeOptsHtml}</select></label>
          <label class="ins-field">Bề dày h (mm)<select id="insSlH" ${dis}>${hOptsHtml}</select></label>
        </div>
      `}

      <label class="ins-field">Công năng phòng (SSOT Tải trọng ↔ MEP)<select id="insSlFn" ${dis}>${fnOptsHtml}</select></label>

      <div style="font-size:10.5px;color:var(--muted);padding:5px 7px;border:1px solid var(--border);border-radius:5px;line-height:1.45;">
        Làm việc: <b>${sel.work_label}</b><br>
        Kích thước: <b>${sel.lx_m.toFixed(2)}×${sel.ly_m.toFixed(2)} m</b> (${sel.area_m2.toFixed(2)} m²)<br>
        Sơ bộ TCVN: <b>h = ${sel.rec_h_mm} mm</b>
      </div>
    `;

    if (state.locked) return;
    document.getElementById("insSlAct").onchange = e => {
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
    document.getElementById("insSlH").onchange = e => {
      helpers.pushUndo(); sel.h_mm = Number(e.target.value); state.dirty = true; helpers.renderAll();
    };
    document.getElementById("insSlFn").onchange = e => {
      helpers.pushUndo(); sel.func_label = e.target.value; state.dirty = true; helpers.renderAll();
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
    recomputeBalconyGeom,
    findBayKey,
    getSlabExtents,
    renderSlabsSVG,
    renderSlabInspector
  };
})();
