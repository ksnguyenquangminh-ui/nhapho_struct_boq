(function() {
  "use strict";

  function evalBeamSizeWarn(bMm, hMm, recB, recH, lenM, isSec, beamType) {
    const bt = String(beamType || "");
    const bi = Math.max(100, Number(bMm || 200));
    const hi = Math.max(150, Number(hMm || 350));
    const rb = Math.max(120, Number(recB || 200));
    const rh = Math.max(200, Number(recH || (isSec ? 300 : 400)));
    const aCur = bi * hi, aRec = rb * rh;
    let minB = isSec ? 150 : 180;
    let ratioLim = isSec ? 18.0 : 16.0;
    if (bt === "Dầm chuyển (đỡ cột)") { minB = 220; ratioLim = 10.0; }
    else if (bt === "Dầm console") { minB = 150; ratioLim = 8.0; }
    else if (bt === "Dầm môi") { minB = 120; ratioLim = 18.0; }
    const tooNarrow = bi < minB;
    const tooShallow = hi < rh;
    const smallerArea = aCur < aRec;
    const spanWarn = (lenM > 0.5 && hi < (lenM * 1000.0) / ratioLim);
    if (!tooNarrow && !tooShallow && !smallerArea && !spanWarn) {
      return { warn: false, msg: `Đạt sơ bộ (${bi}×${hi} ≥ ${rb}×${rh} mm)` };
    }
    const pct = Math.max(0, Math.round(((aRec - aCur) / Math.max(1, aRec)) * 100));
    if (tooNarrow) return { warn: true, msg: `⚠️ Bề rộng b=${bi}mm < ${minB}mm & nhỏ hơn sơ bộ ${rb}×${rh}mm` };
    if (tooShallow && smallerArea) return { warn: true, msg: `⚠️ ${bi}×${hi} nhỏ hơn sơ bộ ${rb}×${rh}mm (giảm ${pct}% tiết diện, h thiếu ${rh - hi}mm)` };
    if (tooShallow) return { warn: true, msg: `⚠️ Chiều cao h=${hi}mm nhỏ hơn sơ bộ h=${rh}mm` };
    if (smallerArea) return { warn: true, msg: `⚠️ ${bi}×${hi} nhỏ hơn sơ bộ ${rb}×${rh}mm (giảm ${pct}%)` };
    return { warn: true, msg: `⚠️ h=${hi}mm nhỏ hơn tỷ lệ nhịp L/${ratioLim} (L=${lenM.toFixed(2)}m)` };
  }

  function computeBeamGeom(bm, state) {
    const bM = Math.max(0.10, Number(bm.b_mm || 200) / 1000.0);
    const halfB = 0.5 * bM;
    const x1 = Number(bm.x1_m || 0), y1 = Number(bm.y1_m || 0);
    const x2 = Number(bm.x2_m || 0), y2 = Number(bm.y2_m || 0);
    const lenM = Math.hypot(x2 - x1, y2 - y1);
    const isHoriz = Math.abs(y2 - y1) <= Math.abs(x2 - x1);
    const midX = state.widthM * 0.5;
    const midY = state.lengthM * 0.5;
    const tolEdge = 1e-3;
    let dxOff = 0, dyOff = 0;

    if (bm.position_role === "Dầm biên" && !bm.is_secondary) {
      if (isHoriz) {
        const ym = 0.5 * (y1 + y2);
        if (ym <= tolEdge || ym >= state.lengthM - tolEdge) {
          dyOff = (ym <= midY + 1e-6 ? 1 : -1) * halfB;
        }
      } else {
        const xm = 0.5 * (x1 + x2);
        if (xm <= tolEdge || xm >= state.widthM - tolEdge) {
          dxOff = (xm <= midX + 1e-6 ? 1 : -1) * halfB;
        }
      }
    }
    const ex1 = x1 + dxOff, ey1 = y1 + dyOff;
    const ex2 = x2 + dxOff, ey2 = y2 + dyOff;
    return {
      bM, halfB, lenM, isHoriz,
      x1: ex1, y1: ey1, x2: ex2, y2: ey2,
      mx: 0.5 * (ex1 + ex2), my: 0.5 * (ey1 + ey2)
    };
  }

  function ptHitsCol(px, py, c, tol) {
    return (px >= c.x0_m - tol && px <= c.x1_m + tol && py >= c.y0_m - tol && py <= c.y1_m + tol);
  }

  function ptDistSeg(px, py, x1, y1, x2, y2) {
    const dx = x2 - x1, dy = y2 - y1;
    const l2 = dx * dx + dy * dy;
    if (l2 <= 1e-9) return Math.hypot(px - x1, py - y1);
    const t = max01(((px - x1) * dx + (py - y1) * dy) / l2);
    return Math.hypot(px - (x1 + t * dx), py - (y1 + t * dy));
  }

  function max01(v) { return Math.max(0, Math.min(1, v)); }

  function classifySupport(bm, g, state, geomById) {
    const cols = state.supportColumns || [];
    const tol = 0.22;
    function endSup(px, py) {
      for (const c of cols) {
        if (ptHitsCol(px, py, c, tol)) return { kind: "col", id: c.id };
      }
      for (const ob of (state.beams || [])) {
        if (!ob.active || ob.beam_id === bm.beam_id) continue;
        const og = geomById.get(ob.beam_id);
        if (!og) continue;
        if (ptDistSeg(px, py, og.x1, og.y1, og.x2, og.y2) <= tol) {
          return { kind: "beam", id: ob.label || ob.beam_id };
        }
      }
      return { kind: "free", id: "" };
    }
    const s1 = endSup(g.x1, g.y1);
    const s2 = endSup(g.x2, g.y2);
    if (s1.kind === "col" && s2.kind === "col") return { floating: false, console: false, label: "Gối Cột–Cột", note: `Gối lên ${s1.id} & ${s2.id}` };
    if ((s1.kind === "col" && s2.kind === "beam") || (s1.kind === "beam" && s2.kind === "col")) return { floating: false, console: false, label: "Gối Cột–Dầm", note: `Gối lên ${s1.id} & ${s2.id}` };
    if (s1.kind === "beam" && s2.kind === "beam") return { floating: false, console: false, label: "Dầm phụ (Dầm–Dầm)", note: `Gối lên ${s1.id} & ${s2.id}` };
    if (s1.kind !== "free" || s2.kind !== "free") return { floating: false, console: true, label: "Dầm Console (1 đầu ngàm)", note: `Ngàm vào ${s1.id || s2.id}, 1 đầu tự do` };
    return { floating: true, console: false, label: "⚠️ Không có gối tựa", note: "Cả 2 đầu dầm chưa chạm cột hoặc dầm đỡ nào!" };
  }

  function nearestVal(arr, val) {
    let best = arr[0] || 0, bd = 1e9;
    for (let i = 0; i < arr.length; i++) {
      const d = Math.abs(arr[i] - val);
      if (d < bd) { bd = d; best = arr[i]; }
    }
    return { val: best, dist: bd };
  }

  function snapBeamPoint(xM, yM, state) {
    if (!state.showSnap) return { xM: Number(xM.toFixed(3)), yM: Number(yM.toFixed(3)) };
    for (const c of (state.supportColumns || [])) {
      if (Math.hypot(c.x_center_m - xM, c.y_center_m - yM) <= 0.22) {
        return { xM: Number(c.x_center_m.toFixed(3)), yM: Number(c.y_center_m.toFixed(3)) };
      }
    }
    let sx = xM, sy = yM;
    let snappedX = false, snappedY = false;
    for (const gx of (state.gridX || [])) { if (Math.abs(gx - xM) <= 0.16) { sx = gx; snappedX = true; break; } }
    for (const gy of (state.gridY || [])) { if (Math.abs(gy - yM) <= 0.16) { sy = gy; snappedY = true; break; } }

    if (!snappedX || !snappedY) {
      let bestP = null, bestD = 0.16;
      for (const bm of (state.beams || [])) {
        if (!bm.active) continue;
        const dx = bm.x2_m - bm.x1_m, dy = bm.y2_m - bm.y1_m;
        const l2 = dx * dx + dy * dy;
        if (l2 < 1e-6) continue;
        const t = max01(((xM - bm.x1_m) * dx + (yM - bm.y1_m) * dy) / l2);
        const px = bm.x1_m + t * dx, py = bm.y1_m + t * dy;
        const d = Math.hypot(xM - px, yM - py);
        if (d < bestD) { bestD = d; bestP = { xM: px, yM: py }; }
      }
      if (bestP) {
        if (!snappedX) sx = bestP.xM;
        if (!snappedY) sy = bestP.yM;
      }
    }

    const stp = state.snapStepM || 0.10;
    if (!snappedX) sx = Math.round(sx / stp) * stp;
    if (!snappedY) sy = Math.round(sy / stp) * stp;
    return { xM: Number(sx.toFixed(3)), yM: Number(sy.toFixed(3)) };
  }

  function renderBeamsSVG(svg, state, worldToSvg) {
    const dark = state.dark;
    const PX_M = state.PX_M;
    const gridCol = dark ? "rgba(148,163,184,0.32)" : "rgba(71,85,105,0.36)";
    const dimCol = dark ? "#94a3b8" : "#334155";
    const txtCol = dark ? "#f1f5f9" : "#0f172a";
    const pillBg = dark ? "rgba(8,15,28,0.90)" : "rgba(255,255,255,0.94)";

    const W = state.widthM * PX_M;
    const L = state.lengthM * PX_M;
    const spanW = state.landscape ? L : W;
    const spanH = state.landscape ? W : L;
    const centerSvg = { x: spanW * 0.5, y: spanH * 0.5 };

    let parts = [];
    let labelParts = [];
    parts.push(`<defs>
      <pattern id="cadDotGrid" width="30" height="30" patternUnits="userSpaceOnUse">
        <circle cx="1" cy="1" r="0.9" fill="${dark ? 'rgba(148,163,184,0.14)' : 'rgba(100,116,139,0.16)'}"/>
      </pattern>
    </defs>`);
    parts.push(`<rect x="0" y="0" width="100%" height="100%" fill="url(#cadDotGrid)"/>`);
    parts.push(`<g id="viewport" transform="translate(${state.tx},${state.ty}) scale(${state.scale})">`);

    // 1. Khung biên khu đất
    parts.push(`<rect x="0" y="0" width="${spanW}" height="${spanH}" fill="${dark ? 'rgba(15,23,42,0.42)' : 'rgba(248,250,252,0.72)'}" stroke="${dark ? '#334155' : '#94a3b8'}" stroke-width="1.3"/>`);

    // 2. Lưới trục, bong bóng trục TCVN & 3 lớp Dim (Chi tiết - Trục - Tổng)
    const gx = state.gridX || [0, state.widthM];
    const gy = state.gridY || [0, state.lengthM];
    if (window.CadOsnapTools) {
      parts.push(window.CadOsnapTools.renderGridAnd3LayerDimsSVG(state, worldToSvg));
    }

    // 3. Giải trước hình học & tập đầu mút dầm phụ để né va chạm nhãn
    const geomById = new Map();
    const secEndpointsSvg = [];
    (state.beams || []).forEach(bm => {
      if (!bm.active) return;
      const g = computeBeamGeom(bm, state);
      geomById.set(bm.beam_id, g);
      if (bm.is_secondary) {
        secEndpointsSvg.push(worldToSvg(g.x1, g.y1));
        secEndpointsSvg.push(worldToSvg(g.x2, g.y2));
      }
    });

    // 4. Vẽ thân các đoạn Dầm (nhãn tên đưa sang labelParts riêng, nằm ngoài thân dầm)
    let activeCount = 0, floatingCount = 0, smallCount = 0;
    (state.beams || []).forEach(bm => {
      if (!bm.active) return;
      activeCount += 1;
      const g = geomById.get(bm.beam_id);
      const sz = evalBeamSizeWarn(bm.b_mm, bm.h_mm, bm.rec_b_mm, bm.rec_h_mm, g.lenM, bm.is_secondary, bm.beam_type);
      const sup = classifySupport(bm, g, state, geomById);
      bm.is_smaller_than_prelim = sz.warn;
      bm.is_floating = sup.floating;
      bm.is_console = sup.console;
      bm.support_label = sup.label;
      bm.support_note = sup.note;
      bm.length_m = Number(g.lenM.toFixed(2));
      if (sup.floating) floatingCount += 1;
      if (sz.warn) smallCount += 1;

      const p1 = worldToSvg(g.x1, g.y1);
      const p2 = worldToSvg(g.x2, g.y2);
      const pm = { x: 0.5 * (p1.x + p2.x), y: 0.5 * (p1.y + p2.y) };
      const lenPx = Math.hypot(p2.x - p1.x, p2.y - p1.y);
      if (lenPx < 2) return;
      const wPx = Math.max(8, g.bM * PX_M);
      const angDeg = Math.atan2(p2.y - p1.y, p2.x - p1.x) * (180.0 / Math.PI);
      const isSel = (bm.beam_id === state.selectedId) || (Array.isArray(state.multiSelectedIds) && state.multiSelectedIds.includes(bm.beam_id)) || (state.tool === 'match' && state.matchSourceId === bm.beam_id) || (state.tool === 'offset' && state.offsetSrcId === bm.beam_id);
      const isPlinth = (bm.beam_type === "Đà kiềng");

      // Auto-Dim khoảng cách cho dầm phụ bên trong ô hoặc dầm đang chọn (bỏ qua dầm ban công BCBM-* đã có 3 lớp Dim chuẩn)
      const isOutsideFootprint = bm.is_secondary && (Math.min(bm.x1_m, bm.x2_m) < -0.02 || Math.max(bm.x1_m, bm.x2_m) > (state.widthM || 4.5) + 0.02 || Math.min(bm.y1_m, bm.y2_m) < -0.02 || Math.max(bm.y1_m, bm.y2_m) > (state.lengthM || 16.5) + 0.02);
      const isBcBmForDim = String(bm.beam_id || "").startsWith("BCBM-") || bm.beam_type === "Dầm console" || bm.beam_type === "Dầm môi" || Boolean(bm.is_console) || isOutsideFootprint;
      if (state.showDims && !isBcBmForDim && (bm.is_secondary || isSel)) {
        if (g.isHoriz) {
          const ny = nearestVal(gy, g.my);
          if (ny.dist > 0.04) {
            const pRef = worldToSvg(g.mx, ny.val);
            const pMid = worldToSvg(g.mx, g.my);
            parts.push(`<line x1="${pRef.x}" y1="${pRef.y}" x2="${pMid.x}" y2="${pMid.y}" stroke="#4ade80" stroke-width="1.2" stroke-dasharray="4 3"/>`);
            const dxM = 0.5 * (pRef.x + pMid.x), dyM = 0.5 * (pRef.y + pMid.y);
            labelParts.push(`<g pointer-events="none"><rect x="${dxM - 22}" y="${dyM - 6}" width="44" height="12" rx="3" fill="${pillBg}" stroke="#4ade80" stroke-width="0.7"/><text x="${dxM}" y="${dyM + 3}" text-anchor="middle" fill="#4ade80" font-size="8" font-weight="700">${Math.round(ny.dist * 1000)}</text></g>`);
          }
        } else {
          const nx = nearestVal(gx, g.mx);
          if (nx.dist > 0.04) {
            const pRef = worldToSvg(nx.val, g.my);
            const pMid = worldToSvg(g.mx, g.my);
            parts.push(`<line x1="${pRef.x}" y1="${pRef.y}" x2="${pMid.x}" y2="${pMid.y}" stroke="#f87171" stroke-width="1.2" stroke-dasharray="4 3"/>`);
            const dxM = 0.5 * (pRef.x + pMid.x), dyM = 0.5 * (pRef.y + pMid.y);
            labelParts.push(`<g pointer-events="none"><rect x="${dxM - 22}" y="${dyM - 6}" width="44" height="12" rx="3" fill="${pillBg}" stroke="#f87171" stroke-width="0.7"/><text x="${dxM}" y="${dyM + 3}" text-anchor="middle" fill="#f87171" font-size="8" font-weight="700">${Math.round(nx.dist * 1000)}</text></g>`);
          }
        }
      }

      const stairRole = String(bm.stair_beam_role || "").toUpperCase();
      let fillCol = isPlinth ? (dark ? "#84cc16" : "#65a30d") : (dark ? "#0ea5e9" : "#0284c7");
      let strokeCol = isPlinth ? (dark ? "#d9f99d" : "#1a2e05") : (dark ? "#bae6fd" : "#0f172a");
      if (sup.floating) { fillCol = "#f97316"; strokeCol = "#fed7aa"; }
      else if (sz.warn) { fillCol = "#ef4444"; strokeCol = "#fecaca"; }
      else if (stairRole === "DT") { fillCol = "#f59e0b"; strokeCol = "#fef08a"; }
      else if (stairRole === "CT") { fillCol = "#ec4899"; strokeCol = "#fbcfe8"; }
      else if (bm.beam_type === "Dầm chuyển (đỡ cột)") { fillCol = "#eab308"; strokeCol = "#fef08a"; }
      else if (bm.beam_type === "Dầm console" || sup.console) { fillCol = "#a855f7"; strokeCol = "#e9d5ff"; }
      else if (bm.beam_type === "Dầm môi") { fillCol = "#c084fc"; strokeCol = "#f3e8ff"; }
      else if (bm.is_secondary) { fillCol = "#10b981"; strokeCol = "#a7f3d0"; }

      const halo = isSel
        ? `<rect x="${-lenPx * 0.5 - 3}" y="${-wPx * 0.5 - 4}" width="${lenPx + 6}" height="${wPx + 8}" rx="3" fill="rgba(56,189,248,0.22)" stroke="#38bdf8" stroke-width="2" stroke-dasharray="4 2"/>`
        : "";

      parts.push(`<g class="beam-node" data-id="${bm.beam_id}" style="cursor:${state.locked ? 'pointer' : (bm.is_secondary ? 'move' : 'pointer')};">
        <g transform="translate(${pm.x},${pm.y}) rotate(${angDeg})">
          ${halo}
          <rect x="${-lenPx * 0.5}" y="${-wPx * 0.5}" width="${lenPx}" height="${wPx}" fill="${fillCol}" fill-opacity="${state.analyticalView ? 0.16 : 0.52}" stroke="${strokeCol}" stroke-width="${isSel ? 2.2 : 1.3}"/>
          <line x1="${-lenPx * 0.5}" y1="0" x2="${lenPx * 0.5}" y2="0" stroke="${strokeCol}" stroke-opacity="0.65" stroke-width="0.9" stroke-dasharray="6 3"/>
        </g>
      </g>`);

      // --- ĐẶT NHÃN TÊN DẦM RA NGOÀI MÉP THÂN DẦM (KHÔNG ĐÈ LÊN THÂN DẦM) ---
      const lbl1 = `${bm.label} (${bm.b_mm}×${bm.h_mm})`;
      const roleTag = stairRole === "DT" ? "🪜 DT Chiếu tới" : (stairRole === "CT" ? "🪜 CT Chân thang" : "");
      const baseTag = sup.floating ? "⚠ Không gối" : (sz.warn ? "⚠ < SB" : (sup.console ? "Console" : (isSel ? `L=${Math.round(g.lenM * 1000)}` : "")));
      const tagWarn = roleTag ? (baseTag ? `${roleTag} • ${baseTag}` : roleTag) : baseTag;
      const tw = Math.max(lbl1.length * 4.8 + 10, tagWarn ? tagWarn.length * 5.2 + 10 : 0);
      const pillH = tagWarn ? 22 : 13;

      // Chuẩn hóa hướng đọc xuôi (trái->phải hoặc trên->dưới)
      let vx = p2.x - p1.x, vy = p2.y - p1.y;
      if (vx < -1e-3 || (Math.abs(vx) <= 1e-3 && vy < 0)) { vx = -vx; vy = -vy; }
      const ux = vx / lenPx, uy = vy / lenPx;
      let txtAng = Math.atan2(vy, vx) * (180.0 / Math.PI);
      if (txtAng > 90) txtAng -= 180;
      if (txtAng < -90) txtAng += 180;

      // Vectơ pháp tuyến đẩy nhãn ra ngoài mép thân dầm
      let nx = uy, ny = -ux; // mặc định: lên trên (dầm ngang) hoặc sang phải (dầm dọc)
      const isBcBm = String(bm.beam_id || "").startsWith("BCBM-");
      if ((bm.position_role === "Dầm biên" && !bm.is_secondary) || isBcBm) {
        // Dầm biên & dầm ban công BCBM: đẩy nhãn ra phía ngoài biên để không chồng lên dầm trong nhà
        const dotOut = (pm.x - centerSvg.x) * nx + (pm.y - centerSvg.y) * ny;
        if (dotOut < -1e-3) { nx = -nx; ny = -ny; }
      } else if (Math.abs(ux) < 0.35) {
        // Dầm đứng bên trong: ưu tiên đặt bên trái mép dầm
        if (nx > 0) { nx = -nx; ny = -ny; }
      } else {
        // Dầm ngang bên trong / dầm phụ: đặt phía trên mép dầm
        if (ny > 0) { nx = -nx; ny = -ny; }
      }

      // Né điểm giao nếu có đầu dầm phụ đâm gần giữa thân dầm này
      let anchorX = pm.x, anchorY = pm.y;
      if (!bm.is_secondary && lenPx > 85) {
        for (const ep of secEndpointsSvg) {
          if (Math.hypot(ep.x - anchorX, ep.y - anchorY) < 28) {
            const shiftDir = ((ep.x - anchorX) * ux + (ep.y - anchorY) * uy) >= 0 ? -1 : 1;
            const slide = Math.min(lenPx * 0.24, 48);
            anchorX += ux * slide * shiftDir;
            anchorY += uy * slide * shiftDir;
            break;
          }
        }
      }

      const offPx = wPx * 0.5 + pillH * 0.5 + 5.5;
      const lx = anchorX + nx * offPx;
      const ly = anchorY + ny * offPx;

      labelParts.push(`<g class="beam-node" data-id="${bm.beam_id}" style="cursor:pointer;">
        <g transform="translate(${lx},${ly}) rotate(${txtAng})">
          <rect x="${-tw * 0.5}" y="${-pillH * 0.5}" width="${tw}" height="${pillH}" rx="3" fill="${pillBg}" stroke="${isSel ? '#38bdf8' : (sup.floating ? '#f97316' : (sz.warn ? '#ef4444' : (stairRole === 'DT' ? '#f59e0b' : (stairRole === 'CT' ? '#ec4899' : (isPlinth ? '#84cc16' : 'rgba(148,163,184,0.35)')))))}" stroke-width="${roleTag ? 1.3 : 0.85}"/>
          <text x="0" y="${tagWarn ? -1.5 : 3.2}" text-anchor="middle" fill="${txtCol}" font-size="8.0" font-weight="700">${lbl1}</text>
          ${tagWarn ? `<text x="0" y="8.2" text-anchor="middle" fill="${sup.floating ? '#fb923c' : (sz.warn ? '#f87171' : (stairRole === 'DT' ? '#fbbf24' : (stairRole === 'CT' ? '#f472b6' : '#c084fc')))}" font-size="7.6" font-weight="800">${tagWarn}</text>` : ""}
        </g>
      </g>`);
    });

    // 5. Vẽ nền Cột đỡ của tầng (trên dầm để nhìn rõ đầu ngàm & bắt điểm)
    if (state.showGhost && (state.supportColumns || []).length > 0) {
      state.supportColumns.forEach(c => {
        const pA = worldToSvg(c.x0_m, c.y0_m), pB = worldToSvg(c.x1_m, c.y1_m);
        const rx = Math.min(pA.x, pB.x), ry = Math.min(pA.y, pB.y);
        const rw = Math.max(9, Math.abs(pB.x - pA.x)), rh = Math.max(9, Math.abs(pB.y - pA.y));
        parts.push(`<rect x="${rx}" y="${ry}" width="${rw}" height="${rh}" fill="${dark ? '#64748b' : '#475569'}" fill-opacity="0.82" stroke="${dark ? '#e2e8f0' : '#0f172a'}" stroke-width="1.3"/>`);
      });
    }

    // 6. Vẽ lớp nhãn dầm trên cùng để không bao giờ bị cột/dầm khác đè chữ
    parts.push(...labelParts);

    // 7. Đường xem trước khi đang vẽ dầm mới (2 điểm click)
    if (!state.locked && state.tool === "add" && state.beamDrawStart) {
      const pStart = worldToSvg(state.beamDrawStart.xM, state.beamDrawStart.yM);
      const drawSr = String(state.beamDrawRole || "").toUpperCase();
      const pvCol = drawSr === "DT" ? "#f59e0b" : (drawSr === "CT" ? "#ec4899" : "#22c55e");
      const pvTxt = drawSr === "DT" ? "#fbbf24" : (drawSr === "CT" ? "#f472b6" : "#4ade80");
      parts.push(`<circle cx="${pStart.x}" cy="${pStart.y}" r="5.5" fill="${pvCol}" stroke="#fff" stroke-width="1.5"/>`);
      if (state.beamDrawHover) {
        const pEnd = worldToSvg(state.beamDrawHover.xM, state.beamDrawHover.yM);
        const lMm = Math.round(Math.hypot(state.beamDrawHover.xM - state.beamDrawStart.xM, state.beamDrawHover.yM - state.beamDrawStart.yM) * 1000);
        const pvLbl = drawSr ? `[${drawSr}] L=${lMm}mm` : `L=${lMm}mm`;
        const pvW = Math.max(64, pvLbl.length * 5.6 + 10);
        parts.push(`<line x1="${pStart.x}" y1="${pStart.y}" x2="${pEnd.x}" y2="${pEnd.y}" stroke="${pvCol}" stroke-width="3" stroke-dasharray="6 3"/>`);
        parts.push(`<circle cx="${pEnd.x}" cy="${pEnd.y}" r="4.5" fill="${pvCol}" stroke="#fff" stroke-width="1.2"/>`);
        const mx = 0.5 * (pStart.x + pEnd.x), my = 0.5 * (pStart.y + pEnd.y);
        parts.push(`<rect x="${mx - pvW * 0.5}" y="${my - 18}" width="${pvW}" height="14" rx="3" fill="${pillBg}" stroke="${pvCol}" stroke-width="1"/>`);
        parts.push(`<text x="${mx}" y="${my - 8}" text-anchor="middle" fill="${pvTxt}" font-size="8.6" font-weight="800">${pvLbl}</text>`);
      }
    }

    const oP = worldToSvg(0, 0);
    parts.push(`<circle cx="${oP.x}" cy="${oP.y}" r="4.2" fill="#fbbf24" stroke="#0f172a" stroke-width="1.2"/>`);

    if (window.CadOsnapTools) {
      parts.push(window.CadOsnapTools.renderAnalyticalOverlaySVG(state, worldToSvg));
      parts.push(window.CadOsnapTools.renderUserDimsSVG(state, worldToSvg));
      parts.push(window.CadOsnapTools.renderTransformPreviewSVG(state, worldToSvg));
      parts.push(window.CadOsnapTools.renderOsnapMarkerSVG(state.activeSnap, worldToSvg, dark));
      if (window.CadAutoCadPro) parts.push(window.CadAutoCadPro.renderProOverlaySVG(state, worldToSvg));
    }
    parts.push(`</g>`);
    svg.innerHTML = parts.join("");

    return { activeCount, floatingCount, smallCount };
  }

  window.StructBeamLayer = {
    evalBeamSizeWarn,
    computeBeamGeom,
    classifySupport,
    snapBeamPoint,
    renderBeamsSVG
  };
})();
