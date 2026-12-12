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

  function dedupCoords(arr, tol) {
    const t = tol || 0.03;
    const sorted = (arr || [])
      .map(v => Number(v))
      .filter(v => Number.isFinite(v))
      .sort((a, b) => a - b);
    const out = [];
    for (let i = 0; i < sorted.length; i++) {
      if (out.length === 0 || Math.abs(sorted[i] - out[out.length - 1]) >= t) {
        out.push(Number(sorted[i].toFixed(3)));
      }
    }
    return out;
  }

  function computeBeamRectBBox(g) {
    const hb = Number(g.halfB || 0.1);
    const dx = Number(g.x2) - Number(g.x1);
    const dy = Number(g.y2) - Number(g.y1);
    const len = Math.hypot(dx, dy);
    if (len < 1e-6) {
      return {
        x0: Number((g.x1 - hb).toFixed(3)), x1: Number((g.x1 + hb).toFixed(3)),
        y0: Number((g.y1 - hb).toFixed(3)), y1: Number((g.y1 + hb).toFixed(3)),
        corners: []
      };
    }
    const nx = (-dy / len) * hb;
    const ny = (dx / len) * hb;
    const c1 = { xM: Number((g.x1 + nx).toFixed(3)), yM: Number((g.y1 + ny).toFixed(3)) };
    const c2 = { xM: Number((g.x1 - nx).toFixed(3)), yM: Number((g.y1 - ny).toFixed(3)) };
    const c3 = { xM: Number((g.x2 + nx).toFixed(3)), yM: Number((g.y2 + ny).toFixed(3)) };
    const c4 = { xM: Number((g.x2 - nx).toFixed(3)), yM: Number((g.y2 - ny).toFixed(3)) };
    const xs = [c1.xM, c2.xM, c3.xM, c4.xM];
    const ys = [c1.yM, c2.yM, c3.yM, c4.yM];
    return {
      x0: Math.min(...xs),
      x1: Math.max(...xs),
      y0: Math.min(...ys),
      y1: Math.max(...ys),
      corners: [c1, c2, c3, c4]
    };
  }

  function computePlanExtents(state, includeUserDims) {
    let minX = 0, maxX = Number(state.widthM || 4.5);
    let minY = 0, maxY = Number(state.lengthM || 16.5);
    const gx = state.gridX || [0, maxX];
    const gy = state.gridY || [0, maxY];
    gx.forEach(v => { minX = Math.min(minX, Number(v)); maxX = Math.max(maxX, Number(v)); });
    gy.forEach(v => { minY = Math.min(minY, Number(v)); maxY = Math.max(maxY, Number(v)); });

    if (state.mode === "slabs") {
      (state.panels || []).forEach(p => {
        if (!p.active) return;
        if (p.kind === "balcony" && window.StructSlabLayer) window.StructSlabLayer.recomputeBalconyGeom(p, state);
        if (p.kind === "custom_slab" && Array.isArray(p.points) && p.points.length >= 3) {
          p.points.forEach(pt => {
            minX = Math.min(minX, Number(pt[0])); maxX = Math.max(maxX, Number(pt[0]));
            minY = Math.min(minY, Number(pt[1])); maxY = Math.max(maxY, Number(pt[1]));
          });
        } else {
          minX = Math.min(minX, Number(p.x0_m || 0)); maxX = Math.max(maxX, Number(p.x1_m || 0));
          minY = Math.min(minY, Number(p.y0_m || 0)); maxY = Math.max(maxY, Number(p.y1_m || 0));
        }
      });
    } else if (state.mode === "beams") {
      (state.beams || []).forEach(bm => {
        if (!bm.active) return;
        const g = window.StructBeamLayer
          ? window.StructBeamLayer.computeBeamGeom(bm, state)
          : { x1: bm.x1_m, y1: bm.y1_m, x2: bm.x2_m, y2: bm.y2_m, halfB: Number(bm.b_mm || 200) / 2000.0 };
        const bb = computeBeamRectBBox(g);
        minX = Math.min(minX, bb.x0); maxX = Math.max(maxX, bb.x1);
        minY = Math.min(minY, bb.y0); maxY = Math.max(maxY, bb.y1);
      });
      (state.supportColumns || []).forEach(c => {
        minX = Math.min(minX, Number(c.x0_m || 0)); maxX = Math.max(maxX, Number(c.x1_m || 0));
        minY = Math.min(minY, Number(c.y0_m || 0)); maxY = Math.max(maxY, Number(c.y1_m || 0));
      });
    } else if (state.mode === "columns") {
      (state.columns || []).forEach(c => {
        if (!c.active) return;
        if (window.StructColLayer) {
          const g = window.StructColLayer.computeColGeom(c, state);
          minX = Math.min(minX, g.x0); maxX = Math.max(maxX, g.x1);
          minY = Math.min(minY, g.y0); maxY = Math.max(maxY, g.y1);
        }
      });
    } else if (state.mode === "substructure") {
      (state.foundations || []).forEach(f => {
        if (f.active === false) return;
        const cx = Number(f.x_m || 0) + Number(f.ecc_x_m || 0);
        const cy = Number(f.y_m || 0) + Number(f.ecc_y_m || 0);
        const hx = 0.5 * Number(f.bx_m || 1.0), hy = 0.5 * Number(f.by_m || 1.0);
        minX = Math.min(minX, cx - hx); maxX = Math.max(maxX, cx + hx);
        minY = Math.min(minY, cy - hy); maxY = Math.max(maxY, cy + hy);
      });
    }

    if (includeUserDims) {
      (state.userDims || []).forEach(d => {
        [d.p1, d.p2, d.p3].forEach(pt => {
          if (!pt) return;
          minX = Math.min(minX, Number(pt.xM)); maxX = Math.max(maxX, Number(pt.xM));
          minY = Math.min(minY, Number(pt.yM)); maxY = Math.max(maxY, Number(pt.yM));
        });
      });
    }

    return {
      minX: Number(minX.toFixed(3)),
      maxX: Number(maxX.toFixed(3)),
      minY: Number(minY.toFixed(3)),
      maxY: Number(maxY.toFixed(3))
    };
  }

  function collectDetailStations(state, ext) {
    const gx = (state.gridX || [0, state.widthM]).map(Number);
    const gy = (state.gridY || [0, state.lengthM]).map(Number);
    const gxMin = gx[0], gxMax = gx[gx.length - 1];
    const gyMin = gy[0], gyMax = gy[gy.length - 1];

    if (state.mode === "columns") {
      // Lớp 1 (Chi tiết cột): bề rộng cột & khoảng thông thủy giữa mặt các cột (không bị trục giữa cắt đôi cột)
      const colDetX = [ext.minX, ext.maxX];
      const colDetY = [ext.minY, ext.maxY];
      (state.columns || []).forEach(c => {
        if (!c.active || !window.StructColLayer) return;
        const g = window.StructColLayer.computeColGeom(c, state);
        colDetX.push(g.x0, g.x1);
        colDetY.push(g.y0, g.y1);
      });
      return {
        detX: dedupCoords(colDetX, 0.04),
        detY: dedupCoords(colDetY, 0.04)
      };
    }

    const detX = gx.slice();
    const detY = gy.slice();
    if (ext.minX < gxMin - 0.04) detX.push(ext.minX);
    if (ext.maxX > gxMax + 0.04) detX.push(ext.maxX);
    if (ext.minY < gyMin - 0.04) detY.push(ext.minY);
    if (ext.maxY > gyMax + 0.04) detY.push(ext.maxY);

    if (state.mode === "beams") {
      const nearGrid = (arr, v) => arr.some(a => Math.abs(a - v) <= 0.15);
      (state.beams || []).forEach(bm => {
        if (!bm.active || !bm.is_secondary) return;
        const g = window.StructBeamLayer
          ? window.StructBeamLayer.computeBeamGeom(bm, state)
          : { x1: bm.x1_m, y1: bm.y1_m, x2: bm.x2_m, y2: bm.y2_m, halfB: Number(bm.b_mm || 200) / 2000.0, isHoriz: Math.abs(bm.y2_m - bm.y1_m) <= Math.abs(bm.x2_m - bm.x1_m) };
        const bb = computeBeamRectBBox(g);
        const bid = String(bm.beam_id || "");
        const isBcBm = bid.startsWith("BCBM-");
        if (isBcBm) {
          if (bid.endsWith("-EDGE")) {
            // Dầm môi ban công: chỉ lấy mặt ngoài cùng (đúng 1200mm) & 2 đầu dọc chiều dài ban công
            if (g.isHoriz) {
              detX.push(bb.x0, bb.x1);
              if (bb.y0 < gyMin - 0.04) detY.push(bb.y0);
              if (bb.y1 > gyMax + 0.04) detY.push(bb.y1);
            } else {
              detY.push(bb.y0, bb.y1);
              if (bb.x0 < gxMin - 0.04) detX.push(bb.x0);
              if (bb.x1 > gxMax + 0.04) detX.push(bb.x1);
            }
          } else {
            // Dầm console: chỉ lấy 2 đầu vươn (trục biên -> mép ngoài ban công), không lấy tim lệch b/2
            if (g.isHoriz) {
              detX.push(bb.x0, bb.x1);
            } else {
              detY.push(bb.y0, bb.y1);
            }
          }
        } else {
          // Dầm phụ bên trong ô sàn: lấy tim dầm khi nằm tách khỏi đường trục lưới (> 150mm)
          if (g.isHoriz) {
            const ym = 0.5 * (g.y1 + g.y2);
            if (!nearGrid(gy, ym)) detY.push(ym);
            if (!nearGrid(gx, g.x1)) detX.push(g.x1);
            if (!nearGrid(gx, g.x2)) detX.push(g.x2);
          } else {
            const xm = 0.5 * (g.x1 + g.x2);
            if (!nearGrid(gx, xm)) detX.push(xm);
            if (!nearGrid(gy, g.y1)) detY.push(g.y1);
            if (!nearGrid(gy, g.y2)) detY.push(g.y2);
          }
        }
      });
    } else if (state.mode === "slabs") {
      (state.panels || []).forEach(p => {
        if (!p.active) return;
        if (p.kind === "balcony" || p.is_subpanel || p.kind === "custom_slab") {
          detX.push(p.x0_m, p.x1_m);
          detY.push(p.y0_m, p.y1_m);
        }
      });
      (state.openings || []).forEach(op => {
        detX.push(op.x0_m, op.x1_m);
        detY.push(op.y0_m, op.y1_m);
      });
    } else if (state.mode === "walls") {
      (state.partitionWalls || []).forEach(pw => {
        detX.push(pw.x1_m, pw.x2_m); detY.push(pw.y1_m, pw.y2_m);
      });
    } else if (state.mode === "stairs") {
      if (state.stair && state.stair.enabled && Array.isArray(state.stair.rect)) {
        detX.push(state.stair.rect[0], state.stair.rect[2]);
        detY.push(state.stair.rect[1], state.stair.rect[3]);
      }
      if (state.elevator && state.elevator.enabled && Array.isArray(state.elevator.rect)) {
        detX.push(state.elevator.rect[0], state.elevator.rect[2]);
        detY.push(state.elevator.rect[1], state.elevator.rect[3]);
      }
    } else if (state.mode === "substructure") {
      (state.foundations || []).forEach(f => {
        if (f.active === false) return;
        const cx = Number(f.x_m || 0) + Number(f.ecc_x_m || 0);
        const cy = Number(f.y_m || 0) + Number(f.ecc_y_m || 0);
        detX.push(cx - 0.5 * f.bx_m, cx + 0.5 * f.bx_m);
        detY.push(cy - 0.5 * f.by_m, cy + 0.5 * f.by_m);
      });
    }

    return {
      detX: dedupCoords(detX, 0.06),
      detY: dedupCoords(detY, 0.06)
    };
  }

  function renderDimChainSVG(stations, axisCoordFn, linePosSvg, isHorizontalChain, col, fontSize, tickLen, pillBg, extStartSvg, extSign) {
    if (!stations || stations.length < 2) return "";
    let out = [];
    const pts = stations.map(v => axisCoordFn(v));
    const first = pts[0], last = pts[pts.length - 1];

    if (isHorizontalChain) {
      out.push(`<line x1="${first.x}" y1="${linePosSvg}" x2="${last.x}" y2="${linePosSvg}" stroke="${col}" stroke-width="1.0"/>`);
      pts.forEach(p => {
        out.push(`<line x1="${p.x}" y1="${extStartSvg}" x2="${p.x}" y2="${linePosSvg + extSign * 4}" stroke="${col}" stroke-opacity="0.32" stroke-width="0.75"/>`);
        out.push(`<line x1="${p.x - tickLen}" y1="${linePosSvg + tickLen}" x2="${p.x + tickLen}" y2="${linePosSvg - tickLen}" stroke="${col}" stroke-width="1.35"/>`);
      });
      for (let i = 0; i < stations.length - 1; i++) {
        const dMm = Math.round(Math.abs(stations[i + 1] - stations[i]) * 1000);
        if (dMm < 50) continue;
        const segPx = Math.abs(pts[i + 1].x - pts[i].x);
        const mx = 0.5 * (pts[i].x + pts[i + 1].x);
        const txt = String(dMm);
        const ty = linePosSvg - 3.5;
        if (segPx < 20) {
          out.push(`<text x="${mx}" y="${ty - (i % 2 === 0 ? 0 : 8)}" text-anchor="middle" fill="${col}" font-size="${Math.max(7.2, fontSize - 1.2)}" font-weight="700">${txt}</text>`);
        } else {
          out.push(`<text x="${mx}" y="${ty}" text-anchor="middle" fill="${col}" font-size="${fontSize}" font-weight="700">${txt}</text>`);
        }
      }
    } else {
      out.push(`<line x1="${linePosSvg}" y1="${first.y}" x2="${linePosSvg}" y2="${last.y}" stroke="${col}" stroke-width="1.0"/>`);
      pts.forEach(p => {
        out.push(`<line x1="${extStartSvg}" y1="${p.y}" x2="${linePosSvg + extSign * 4}" y2="${p.y}" stroke="${col}" stroke-opacity="0.32" stroke-width="0.75"/>`);
        out.push(`<line x1="${linePosSvg - tickLen}" y1="${p.y + tickLen}" x2="${linePosSvg + tickLen}" y2="${p.y - tickLen}" stroke="${col}" stroke-width="1.35"/>`);
      });
      for (let i = 0; i < stations.length - 1; i++) {
        const dMm = Math.round(Math.abs(stations[i + 1] - stations[i]) * 1000);
        if (dMm < 50) continue;
        const segPx = Math.abs(pts[i + 1].y - pts[i].y);
        const my = 0.5 * (pts[i].y + pts[i + 1].y);
        const txt = String(dMm);
        const tx = linePosSvg - 4.2;
        if (segPx < 20) {
          out.push(`<text x="${tx - (i % 2 === 0 ? 0 : 8)}" y="${my}" text-anchor="middle" fill="${col}" font-size="${Math.max(7.2, fontSize - 1.2)}" font-weight="700" transform="rotate(-90 ${tx - (i % 2 === 0 ? 0 : 8)} ${my})">${txt}</text>`);
        } else {
          out.push(`<text x="${tx}" y="${my}" text-anchor="middle" fill="${col}" font-size="${fontSize}" font-weight="700" transform="rotate(-90 ${tx} ${my})">${txt}</text>`);
        }
      }
    }
    return out.join("");
  }

  function renderGridAnd3LayerDimsSVG(state, worldToSvg) {
    const dark = state.dark;
    const gridCol = dark ? "rgba(148,163,184,0.32)" : "rgba(71,85,105,0.36)";
    const detCol = dark ? "#38bdf8" : "#0284c7";
    const axisCol = dark ? "#cbd5e1" : "#334155";
    const totCol = dark ? "#fbbf24" : "#b45309";
    const txtCol = dark ? "#f1f5f9" : "#0f172a";
    const pillBg = dark ? "rgba(8,15,28,0.88)" : "rgba(255,255,255,0.92)";

    const gx = state.gridX || [0, state.widthM];
    const gy = state.gridY || [0, state.lengthM];
    const gxL = state.gridXLabels || gx.map((_, i) => String(i + 1));
    const gyL = state.gridYLabels || gy.map((_, i) => String.fromCharCode(65 + i));

    const ext = computePlanExtents(state);
    const pMin = worldToSvg(ext.minX, ext.minY);
    const pMax = worldToSvg(ext.maxX, ext.maxY);
    const svgMinX = Math.min(pMin.x, pMax.x);
    const svgMaxX = Math.max(pMin.x, pMax.x);
    const svgMinY = Math.min(pMin.y, pMax.y);
    const svgMaxY = Math.max(pMin.y, pMax.y);

    const hasDims = Boolean(state.showDims);
    const padL1 = 24, padL2 = 46, padL3 = 68;
    const bubbleOff = hasDims ? 100 : 38;
    const lineEndOff = bubbleOff - 14;
    const farOff = 24;

    let parts = [];

    // 1. Lưới trục & bong bóng trục TCVN (tự né ban công & nằm ngoài 3 lớp Dim)
    gx.forEach((xM, i) => {
      const p0 = worldToSvg(xM, 0);
      if (!state.landscape) {
        parts.push(`<line x1="${p0.x}" y1="${svgMinY - farOff}" x2="${p0.x}" y2="${svgMaxY + lineEndOff}" stroke="${gridCol}" stroke-width="1.05" stroke-dasharray="9 4 2 4"/>`);
        parts.push(`<circle cx="${p0.x}" cy="${svgMaxY + bubbleOff}" r="13.5" fill="${dark ? '#1e293b' : '#fff'}" stroke="#38bdf8" stroke-width="1.5"/>`);
        parts.push(`<text x="${p0.x}" y="${svgMaxY + bubbleOff + 4}" text-anchor="middle" fill="${txtCol}" font-size="10.8" font-weight="700">${gxL[i] || (i + 1)}</text>`);
      } else {
        parts.push(`<line x1="${svgMinX - lineEndOff}" y1="${p0.y}" x2="${svgMaxX + farOff}" y2="${p0.y}" stroke="${gridCol}" stroke-width="1.05" stroke-dasharray="9 4 2 4"/>`);
        parts.push(`<circle cx="${svgMinX - bubbleOff}" cy="${p0.y}" r="13.5" fill="${dark ? '#1e293b' : '#fff'}" stroke="#38bdf8" stroke-width="1.5"/>`);
        parts.push(`<text x="${svgMinX - bubbleOff}" y="${p0.y + 4}" text-anchor="middle" fill="${txtCol}" font-size="10.8" font-weight="700">${gxL[i] || (i + 1)}</text>`);
      }
    });

    gy.forEach((yM, i) => {
      const p0 = worldToSvg(0, yM);
      if (!state.landscape) {
        parts.push(`<line x1="${svgMinX - lineEndOff}" y1="${p0.y}" x2="${svgMaxX + farOff}" y2="${p0.y}" stroke="${gridCol}" stroke-width="1.05" stroke-dasharray="9 4 2 4"/>`);
        parts.push(`<circle cx="${svgMinX - bubbleOff}" cy="${p0.y}" r="13.5" fill="${dark ? '#1e293b' : '#fff'}" stroke="#38bdf8" stroke-width="1.5"/>`);
        parts.push(`<text x="${svgMinX - bubbleOff}" y="${p0.y + 4}" text-anchor="middle" fill="${txtCol}" font-size="10.8" font-weight="700">${gyL[i] || String.fromCharCode(65 + i)}</text>`);
      } else {
        parts.push(`<line x1="${p0.x}" y1="${svgMinY - farOff}" x2="${p0.x}" y2="${svgMaxY + lineEndOff}" stroke="${gridCol}" stroke-width="1.05" stroke-dasharray="9 4 2 4"/>`);
        parts.push(`<circle cx="${p0.x}" cy="${svgMaxY + bubbleOff}" r="13.5" fill="${dark ? '#1e293b' : '#fff'}" stroke="#38bdf8" stroke-width="1.5"/>`);
        parts.push(`<text x="${p0.x}" y="${svgMaxY + bubbleOff + 4}" text-anchor="middle" fill="${txtCol}" font-size="10.8" font-weight="700">${gyL[i] || String.fromCharCode(65 + i)}</text>`);
      }
    });

    // 2. 3 lớp Dim chuẩn TCVN (Lớp 1: Chi tiết -> Lớp 2: Dim trục -> Lớp 3: Dim tổng phủ bì)
    if (hasDims) {
      const det = collectDetailStations(state, ext);
      const totX = dedupCoords([ext.minX, ext.maxX], 0.05);
      const totY = dedupCoords([ext.minY, ext.maxY], 0.05);
      const axX = dedupCoords(gx, 0.05);
      const axY = dedupCoords(gy, 0.05);

      const xFn = v => worldToSvg(v, 0);
      const yFn = v => worldToSvg(0, v);

      if (!state.landscape) {
        // Phương X nằm phía DƯỚI (ngang)
        parts.push(`<g class="cad-dim-3layer" pointer-events="none">`);
        parts.push(renderDimChainSVG(det.detX, xFn, svgMaxY + padL1, true, detCol, 8.4, 3.0, pillBg, svgMaxY + 4, 1));
        parts.push(renderDimChainSVG(axX, xFn, svgMaxY + padL2, true, axisCol, 9.2, 3.6, pillBg, svgMaxY + 4, 1));
        parts.push(renderDimChainSVG(totX, xFn, svgMaxY + padL3, true, totCol, 9.8, 4.0, pillBg, svgMaxY + 4, 1));
        // Phương Y nằm phía TRÁI (đứng)
        parts.push(renderDimChainSVG(det.detY, yFn, svgMinX - padL1, false, detCol, 8.4, 3.0, pillBg, svgMinX - 4, -1));
        parts.push(renderDimChainSVG(axY, yFn, svgMinX - padL2, false, axisCol, 9.2, 3.6, pillBg, svgMinX - 4, -1));
        parts.push(renderDimChainSVG(totY, yFn, svgMinX - padL3, false, totCol, 9.8, 4.0, pillBg, svgMinX - 4, -1));
        parts.push(`</g>`);
      } else {
        // Phương Y nằm phía DƯỚI (ngang)
        parts.push(`<g class="cad-dim-3layer" pointer-events="none">`);
        parts.push(renderDimChainSVG(det.detY, yFn, svgMaxY + padL1, true, detCol, 8.4, 3.0, pillBg, svgMaxY + 4, 1));
        parts.push(renderDimChainSVG(axY, yFn, svgMaxY + padL2, true, axisCol, 9.2, 3.6, pillBg, svgMaxY + 4, 1));
        parts.push(renderDimChainSVG(totY, yFn, svgMaxY + padL3, true, totCol, 9.8, 4.0, pillBg, svgMaxY + 4, 1));
        // Phương X nằm phía TRÁI (đứng)
        parts.push(renderDimChainSVG(det.detX, xFn, svgMinX - padL1, false, detCol, 8.4, 3.0, pillBg, svgMinX - 4, -1));
        parts.push(renderDimChainSVG(axX, xFn, svgMinX - padL2, false, axisCol, 9.2, 3.6, pillBg, svgMinX - 4, -1));
        parts.push(renderDimChainSVG(totX, xFn, svgMinX - padL3, false, totCol, 9.8, 4.0, pillBg, svgMinX - 4, -1));
        parts.push(`</g>`);
      }
    }

    return parts.join("");
  }

  function computeUserDimGeometry(p1, p2, p3, forceAlign) {
    const dx = p2.xM - p1.xM;
    const dy = p2.yM - p1.yM;
    const minX = Math.min(p1.xM, p2.xM), maxX = Math.max(p1.xM, p2.xM);
    const minY = Math.min(p1.yM, p2.yM), maxY = Math.max(p1.yM, p2.yM);

    let mode = "aligned";
    if (!forceAlign) {
      if (Math.abs(dy) <= 0.025) mode = "horiz_x";
      else if (Math.abs(dx) <= 0.025) mode = "vert_y";
      else if (p3) {
        const outY = (p3.yM < minY - 0.08 || p3.yM > maxY + 0.08);
        const outX = (p3.xM < minX - 0.08 || p3.xM > maxX + 0.08);
        if (outY && !outX) mode = "horiz_x";
        else if (outX && !outY) mode = "vert_y";
        else mode = "aligned";
      }
    }

    if (mode === "horiz_x") {
      const yLine = p3 ? p3.yM : (0.5 * (p1.yM + p2.yM) - 0.5);
      return {
        mode,
        d1: { xM: p1.xM, yM: yLine },
        d2: { xM: p2.xM, yM: yLine },
        distMm: Math.round(Math.abs(dx) * 1000)
      };
    }
    if (mode === "vert_y") {
      const xLine = p3 ? p3.xM : (0.5 * (p1.xM + p2.xM) - 0.5);
      return {
        mode,
        d1: { xM: xLine, yM: p1.yM },
        d2: { xM: xLine, yM: p2.yM },
        distMm: Math.round(Math.abs(dy) * 1000)
      };
    }

    // Aligned dim song song P1->P2
    const len = Math.max(1e-6, Math.hypot(dx, dy));
    const nx = -dy / len, ny = dx / len;
    const off = p3 ? ((p3.xM - p1.xM) * nx + (p3.yM - p1.yM) * ny) : 0.45;
    return {
      mode: "aligned",
      d1: { xM: p1.xM + nx * off, yM: p1.yM + ny * off },
      d2: { xM: p2.xM + nx * off, yM: p2.yM + ny * off },
      distMm: Math.round(len * 1000)
    };
  }

  function renderSingleUserDimSVG(dim, worldToSvg, dark, isSel, isPreview) {
    const geom = computeUserDimGeometry(dim.p1, dim.p2, dim.p3, Boolean(dim.forceAlign));
    if (geom.distMm < 1) return "";
    const sP1 = worldToSvg(dim.p1.xM, dim.p1.yM);
    const sP2 = worldToSvg(dim.p2.xM, dim.p2.yM);
    const sD1 = worldToSvg(geom.d1.xM, geom.d1.yM);
    const sD2 = worldToSvg(geom.d2.xM, geom.d2.yM);

    const col = isSel ? "#38bdf8" : (isPreview ? "#facc15" : (dark ? "#4ade80" : "#15803d"));
    const pillBg = dark ? "rgba(8,15,28,0.92)" : "rgba(255,255,255,0.95)";
    const vx = sD2.x - sD1.x, vy = sD2.y - sD1.y;
    const lenPx = Math.max(1, Math.hypot(vx, vy));
    const ux = vx / lenPx, uy = vy / lenPx;
    let ang = Math.atan2(vy, vx) * (180.0 / Math.PI);
    if (ang > 90) ang -= 180;
    if (ang < -90) ang += 180;

    // Tick 45 độ chuẩn AutoCAD
    const tdx = (ux - uy) * 3.8, tdy = (uy + ux) * 3.8;
    const mx = 0.5 * (sD1.x + sD2.x), my = 0.5 * (sD1.y + sD2.y);
    const txt = String(geom.distMm);
    const tw = Math.max(30, txt.length * 5.6 + 10);
    const dash = isPreview ? ' stroke-dasharray="5 3"' : "";
    const cls = isPreview ? "" : ` class="user-dim-node" data-id="${dim.id}" style="cursor:pointer;"`;

    return `<g${cls}${isPreview ? ' pointer-events="none"' : ""}>
      <line x1="${sP1.x}" y1="${sP1.y}" x2="${sD1.x}" y2="${sD1.y}" stroke="${col}" stroke-opacity="0.55" stroke-width="1" stroke-dasharray="3 2"/>
      <line x1="${sP2.x}" y1="${sP2.y}" x2="${sD2.x}" y2="${sD2.y}" stroke="${col}" stroke-opacity="0.55" stroke-width="1" stroke-dasharray="3 2"/>
      <line x1="${sD1.x}" y1="${sD1.y}" x2="${sD2.x}" y2="${sD2.y}" stroke="${col}" stroke-width="${isSel ? 2.4 : 1.5}"${dash}/>
      <line x1="${sD1.x}" y1="${sD1.y}" x2="${sD2.x}" y2="${sD2.y}" stroke="transparent" stroke-width="12"/>
      <line x1="${sD1.x - tdx}" y1="${sD1.y - tdy}" x2="${sD1.x + tdx}" y2="${sD1.y + tdy}" stroke="${col}" stroke-width="1.8"/>
      <line x1="${sD2.x - tdx}" y1="${sD2.y - tdy}" x2="${sD2.x + tdx}" y2="${sD2.y + tdy}" stroke="${col}" stroke-width="1.8"/>
      <g transform="translate(${mx},${my}) rotate(${ang})">
        <rect x="${-tw * 0.5}" y="-14" width="${tw}" height="13" rx="3" fill="${pillBg}" stroke="${col}" stroke-width="${isSel ? 1.4 : 0.9}"/>
        <text x="0" y="-4.8" text-anchor="middle" fill="${col}" font-size="8.8" font-weight="800">${txt}</text>
      </g>
    </g>`;
  }

  function renderUserDimsSVG(state, worldToSvg) {
    const dark = state.dark;
    let parts = [];
    if (state.showDims && Array.isArray(state.userDims) && state.userDims.length > 0) {
      state.userDims.forEach(d => {
        const isSel = (state.selectedKind === "dim" && state.selectedId === d.id);
        parts.push(renderSingleUserDimSVG(d, worldToSvg, dark, isSel, false));
      });
    }
    if (!state.notDrawn && state.tool === "dim" && Array.isArray(state.dimPts) && state.dimPts.length > 0 && state.dimHover) {
      if (state.dimPts.length === 1) {
        const p1 = worldToSvg(state.dimPts[0].xM, state.dimPts[0].yM);
        const p2 = worldToSvg(state.dimHover.xM, state.dimHover.yM);
        const dMm = Math.round(Math.hypot(state.dimHover.xM - state.dimPts[0].xM, state.dimHover.yM - state.dimPts[0].yM) * 1000);
        const mx = 0.5 * (p1.x + p2.x), my = 0.5 * (p1.y + p2.y);
        const pillBg = dark ? "rgba(8,15,28,0.92)" : "rgba(255,255,255,0.95)";
        parts.push(`<g pointer-events="none">
          <circle cx="${p1.x}" cy="${p1.y}" r="4.5" fill="#facc15" stroke="#0f172a" stroke-width="1.2"/>
          <line x1="${p1.x}" y1="${p1.y}" x2="${p2.x}" y2="${p2.y}" stroke="#facc15" stroke-width="1.6" stroke-dasharray="5 3"/>
          <rect x="${mx - 28}" y="${my - 15}" width="56" height="14" rx="3" fill="${pillBg}" stroke="#facc15" stroke-width="0.9"/>
          <text x="${mx}" y="${my - 5}" text-anchor="middle" fill="#facc15" font-size="8.6" font-weight="800">${dMm}mm</text>
        </g>`);
      } else if (state.dimPts.length >= 2) {
        parts.push(renderSingleUserDimSVG(
          { id: "_prev", p1: state.dimPts[0], p2: state.dimPts[1], p3: state.dimHover, forceAlign: Boolean(state.dimShift) },
          worldToSvg, dark, false, true
        ));
      }
    }
    return parts.join("");
  }

  function collectSnapCandidates(state, excludeId) {
    const pts = [];
    const gx = state.gridX || [0, state.widthM];
    const gy = state.gridY || [0, state.lengthM];
    const os = state.osnap || { int: true, end: true, mid: true, cen: true, per: true, grid: true };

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
        const g = window.StructColLayer.computeColGeom(c, state);
        pushBoxSnaps(g.x0, g.y0, g.x1, g.y1);
      });
      (state.ghostColumns || []).forEach(g => pushBoxSnaps(g.x0_m, g.y0_m, g.x1_m, g.y1_m));
    } else {
      (state.supportColumns || []).forEach(c => pushBoxSnaps(c.x0_m, c.y0_m, c.x1_m, c.y1_m));
    }

    const bmList = (state.mode === "beams") ? (state.beams || []) : (state.supportBeams || []);
    bmList.forEach(bm => {
      if (bm.active === false || bm.beam_id === excludeId) return;
      const g = (state.mode === "beams" && window.StructBeamLayer)
        ? window.StructBeamLayer.computeBeamGeom(bm, state)
        : { x1: bm.x1_m, y1: bm.y1_m, x2: bm.x2_m, y2: bm.y2_m, halfB: Number(bm.b_mm || 200) / 2000.0, isHoriz: Math.abs(bm.y2_m - bm.y1_m) <= Math.abs(bm.x2_m - bm.x1_m) };
      if (os.end) {
        pts.push({ xM: g.x1, yM: g.y1, type: "end", prio: 2 });
        pts.push({ xM: g.x2, yM: g.y2, type: "end", prio: 2 });
        const bbSnap = computeBeamRectBBox(g);
        (bbSnap.corners || []).forEach(cn => pts.push({ xM: cn.xM, yM: cn.yM, type: "end", prio: 2.2 }));
      }
      if (os.mid) {
        pts.push({ xM: 0.5 * (g.x1 + g.x2), yM: 0.5 * (g.y1 + g.y2), type: "mid", prio: 3 });
      }
    });

    if (state.mode === "slabs") {
      (state.panels || []).forEach(p => {
        if (!p.active) return;
        if (p.kind === "custom_slab" && Array.isArray(p.points)) {
          p.points.forEach(pt => { if (os.end) pts.push({ xM: Number(pt[0]), yM: Number(pt[1]), type: "end", prio: 2 }); });
        } else if (p.kind === "balcony" || p.is_subpanel) {
          pushBoxSnaps(p.x0_m, p.y0_m, p.x1_m, p.y1_m);
        }
      });
      (state.openings || []).forEach(op => {
        if (op.id === excludeId) return;
        pushBoxSnaps(op.x0_m, op.y0_m, op.x1_m, op.y1_m);
      });
    } else if (state.mode === "substructure") {
      (state.foundations || []).forEach(f => {
        if (f.active === false) return;
        const cx = Number(f.x_m || 0) + Number(f.ecc_x_m || 0);
        const cy = Number(f.y_m || 0) + Number(f.ecc_y_m || 0);
        pushBoxSnaps(cx - 0.5 * f.bx_m, cy - 0.5 * f.by_m, cx + 0.5 * f.bx_m, cy + 0.5 * f.by_m);
      });
    } else if (state.mode === "stairs") {
      if (state.stair && state.stair.enabled && Array.isArray(state.stair.rect)) {
        pushBoxSnaps(state.stair.rect[0], state.stair.rect[1], state.stair.rect[2], state.stair.rect[3]);
      }
      if (state.elevator && state.elevator.enabled && Array.isArray(state.elevator.rect)) {
        pushBoxSnaps(state.elevator.rect[0], state.elevator.rect[1], state.elevator.rect[2], state.elevator.rect[3]);
      }
    }
    if (window.StructUnifiedScene && window.StructUnifiedScene.collectCrossLayerOsnapPoints) {
      window.StructUnifiedScene.collectCrossLayerOsnapPoints(state, pts, computeBeamRectBBox);
    } else if (state.mode === "walls") {
      (state.partitionWalls || []).forEach(pw => {
        if (os.end) {
          pts.push({ xM: pw.x1_m, yM: pw.y1_m, type: "end", prio: 2 });
          pts.push({ xM: pw.x2_m, yM: pw.y2_m, type: "end", prio: 2 });
        }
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
    let dxM = state.xformHover.xM - state.xformBase.xM;
    let dyM = state.xformHover.yM - state.xformBase.yM;
    let dynTyped = false;
    if (state.dynInput && window.CadAutoCadPro) {
      const vec = window.CadAutoCadPro.parseDynamicInputVectorM(state.dynInput, state.xformBase, state.xformHover, state.ortho);
      if (vec) {
        dxM = vec.dxM;
        dyM = vec.dyM;
        dynTyped = true;
      }
    }
    const p0 = worldToSvg(state.xformBase.xM, state.xformBase.yM);
    const p1 = worldToSvg(state.xformBase.xM + dxM, state.xformBase.yM + dyM);
    const distMm = Math.round(Math.hypot(dxM, dyM) * 1000);
    const dxMm = Math.round(dxM * 1000), dyMm = Math.round(dyM * 1000);

    let ghost = "";
    if (state.mode === "grid" && window.StructGridLayer && window.StructGridLayer.renderGridTransformGhost) {
      ghost = window.StructGridLayer.renderGridTransformGhost(state, worldToSvg, dxM, dyM, col);
    } else if (state.mode === "columns") {
      const sel = (state.columns || []).find(c => c.id === state.selectedId && c.active);
      if (sel) {
        const g = window.StructColLayer.computeColGeom(sel, state);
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
    const txt = dynTyped ? `${isCopy ? "COPY" : "MOVE"} ⌨️ ${state.dynInput} mm → D=${distMm}mm (Enter)` : `${isCopy ? "COPY" : "MOVE"} D=${distMm}mm • Gõ số mm + Enter`;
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


  function ptDistSegProj(px, py, x1, y1, x2, y2) {
    const dx = x2 - x1, dy = y2 - y1;
    const l2 = dx * dx + dy * dy;
    if (l2 <= 1e-9) return { dist: Math.hypot(px - x1, py - y1), qx: x1, qy: y1 };
    const t = Math.max(0, Math.min(1, ((px - x1) * dx + (py - y1) * dy) / l2));
    const qx = x1 + t * dx, qy = y1 + t * dy;
    return { dist: Math.hypot(px - qx, py - qy), qx, qy };
  }

  function hasCollinearBackspanJS(b1, b2, jx, jy) {
    const tol = 0.22;
    const d1a = Math.hypot(b1.x1 - jx, b1.y1 - jy);
    const v1x = (d1a <= tol) ? (b1.x2 - b1.x1) : (b1.x1 - b1.x2);
    const v1y = (d1a <= tol) ? (b1.y2 - b1.y1) : (b1.y1 - b1.y2);
    const l1 = Math.hypot(v1x, v1y);
    if (l1 < 1e-4) return false;
    const d2a = Math.hypot(b2.x1 - jx, b2.y1 - jy);
    const d2b = Math.hypot(b2.x2 - jx, b2.y2 - jy);
    if (Math.min(d2a, d2b) > tol) return false;
    const v2x = (d2a <= d2b) ? (b2.x2 - b2.x1) : (b2.x1 - b2.x2);
    const v2y = (d2a <= d2b) ? (b2.y2 - b2.y1) : (b2.y1 - b2.y2);
    const l2 = Math.hypot(v2x, v2y);
    if (l2 < 0.30) return false;
    const dot = (v1x / l1) * (v2x / l2) + (v1y / l1) * (v2y / l2);
    return dot <= -0.85;
  }

  function appendBeamEccentricityChecksJS(state, res) {
    const cols = state.supportColumns || [];
    const gridItems = (state.beams || [])
      .filter(bm => bm.active && !bm.is_secondary)
      .map(bm => ({
        bm,
        g: window.StructBeamLayer
          ? window.StructBeamLayer.computeBeamGeom(bm, state)
          : { x1: bm.x1_m, y1: bm.y1_m, x2: bm.x2_m, y2: bm.y2_m }
      }));
    const seenEccPair = new Set();
    for (let i = 0; i < gridItems.length; i++) {
      const a = gridItems[i], ab = a.bm;
      const aHoriz = Math.abs(ab.y2_m - ab.y1_m) <= Math.abs(ab.x2_m - ab.x1_m);
      for (let j = i + 1; j < gridItems.length; j++) {
        const b = gridItems[j], bb = b.bm;
        const bHoriz = Math.abs(bb.y2_m - bb.y1_m) <= Math.abs(bb.x2_m - bb.x1_m);
        if (aHoriz !== bHoriz) continue;
        const shareEnd = (
          Math.hypot(ab.x1_m - bb.x1_m, ab.y1_m - bb.y1_m) < 0.05 ||
          Math.hypot(ab.x1_m - bb.x2_m, ab.y1_m - bb.y2_m) < 0.05 ||
          Math.hypot(ab.x2_m - bb.x1_m, ab.y2_m - bb.y1_m) < 0.05 ||
          Math.hypot(ab.x2_m - bb.x2_m, ab.y2_m - bb.y2_m) < 0.05
        );
        if (!shareEnd || Math.abs(Number(ab.b_mm) - Number(bb.b_mm)) < 100) continue;
        const stepMm = Math.round((aHoriz ? Math.abs(a.g.y1 - b.g.y1) : Math.abs(a.g.x1 - b.g.x1)) * 1000);
        if (stepMm >= 45) {
          const pk = [ab.beam_id, bb.beam_id].sort().join("|");
          if (seenEccPair.has(pk)) continue;
          seenEccPair.add(pk);
          res.issues.push({
            code: "CHK-ECC-BM-STEP", severity: "warning", id: ab.beam_id,
            title: `Lệch tim dầm biên ${stepMm}mm (${ab.label} b=${ab.b_mm} ↔ ${bb.label} b=${bb.b_mm})`,
            detail: "Mô hình FEM giữ đường trục thẳng & xét lệch tâm cứng (Rigid Offset) trong FEM 3D.",
            fixable: false
          });
          res.femReasons.push(`Bước nhảy tim dầm biên ${stepMm}mm (${ab.label} ↔ ${bb.label}) — khuyến nghị FEM 3D.`);
        }
      }
      for (const ep of [{ x: ab.x1_m, y: ab.y1_m }, { x: ab.x2_m, y: ab.y2_m }]) {
        const nc = cols.find(c => Math.hypot(c.x_center_m - ep.x, c.y_center_m - ep.y) <= 0.42);
        if (!nc) continue;
        const eccMm = Math.round((aHoriz ? Math.abs(a.g.y1 - nc.y_center_m) : Math.abs(a.g.x1 - nc.x_center_m)) * 1000);
        if (eccMm > 65) {
          res.issues.push({
            code: "CHK-ECC-BM-COL", severity: "warning", id: ab.beam_id,
            title: `Tim dầm ${ab.label} lệch ${eccMm}mm so với tâm cột ${nc.id}`,
            detail: "Sơ đồ FEM 3D tự nối liên kết cứng Rigid Offset để xét đủ xoắn & lệch tâm cột.",
            fixable: false
          });
          res.femReasons.push(`Lệch tim dầm–cột ${eccMm}mm (${ab.label}/${nc.id}) — khuyến nghị FEM 3D.`);
          break;
        }
      }
    }
    res.femReasons = Array.from(new Set(res.femReasons || []));
    res.errorCount = res.issues.filter(it => it.severity === "error").length;
    res.warnCount = res.issues.filter(it => it.severity === "warning").length;
    if (res.femReasons.length > 0) res.femAdvice = "3D_RECOMMENDED";
  }

  function runCadCheckModelJS(state) {
    const res = _runCadCheckModelCoreJS(state);
    if (state.mode === "beams" && res && Array.isArray(res.issues)) {
      appendBeamEccentricityChecksJS(state, res);
    }
    return res;
  }

  function _runCadCheckModelCoreJS(state) {
    if ((state.mode === "walls" || state.mode === "stairs" || state.mode === "substructure") && window.StructAuxCadLayer) {
      return window.StructAuxCadLayer.runAuxCheckModelJS(state);
    }
    const issues = [];
    const femReasons = [];

    if (state.mode === "columns") {
      const ghosts = state.ghostColumns || [];
      (state.columns || []).forEach(c => {
        if (!c.active || !window.StructColLayer) return;
        const g = window.StructColLayer.computeColGeom(c, state);
        const isPlanted = window.StructColLayer.checkPlanted(c, g, state);
        const fem = window.StructColLayer.analyzeColFemJS(c, g, isPlanted, state);
        if (fem.severity === "danger") {
          issues.push({ code: "CHK-COL-FEM", severity: "error", id: c.id, title: `${c.id}: ${fem.badge}`, detail: fem.msg, fixable: false });
          femReasons.push(`Cột ${c.id} rời trục hoặc cấy giữa sàn — nên dùng FEM 3D.`);
        } else if (fem.severity === "warn") {
          issues.push({ code: "CHK-COL-WARN", severity: "warning", id: c.id, title: `${c.id}: ${fem.badge}`, detail: fem.msg, fixable: false });
        }
        if (ghosts.length) {
          const gl = ghosts.find(gh => gh.x0_m <= g.x1 + 0.05 && gh.x1_m >= g.x0 - 0.05 && gh.y0_m <= g.y1 + 0.05 && gh.y1_m >= g.y0 - 0.05);
          if (gl && ((gl.b_mm && c.b_mm > gl.b_mm) || (gl.h_mm && c.h_mm > gl.h_mm))) {
            issues.push({
              code: "CHK-COL-STEP", severity: "error", id: c.id,
              title: `Cột ${c.id} giật ngược tiết diện lớn hơn tầng dưới`,
              detail: `Tầng này ${c.b_mm}×${c.h_mm} > tầng dưới ${gl.b_mm}×${gl.h_mm} mm.`,
              fixable: false
            });
          }
        }
      });
    } else if (state.mode === "beams") {
      const cols = state.supportColumns || [];
      const activeBeams = (state.beams || []).filter(b => b.active);
      const geoms = activeBeams.map(b => ({
        bm: b,
        g: window.StructBeamLayer ? window.StructBeamLayer.computeBeamGeom(b, state) : { x1: b.x1_m, y1: b.y1_m, x2: b.x2_m, y2: b.y2_m, lenM: Math.hypot(b.x2_m - b.x1_m, b.y2_m - b.y1_m) }
      }));
      const seen = [];
      const dupIds = new Set();
      geoms.forEach(({ bm, g }) => {
        if (g.lenM < 0.15) {
          dupIds.add(bm.beam_id);
          issues.push({ code: "CHK-SHORT", severity: "error", id: bm.beam_id, title: `Đoạn dầm ${bm.label} quá ngắn (${Math.round(g.lenM * 1000)}mm)`, detail: "Dễ gây ma trận độ cứng FEM mất ổn định.", fixable: Boolean(bm.is_secondary) });
          return;
        }
        const dup = seen.find(s =>
          (Math.hypot(g.x1 - s.x1, g.y1 - s.y1) <= 0.08 && Math.hypot(g.x2 - s.x2, g.y2 - s.y2) <= 0.08) ||
          (Math.hypot(g.x1 - s.x2, g.y1 - s.y2) <= 0.08 && Math.hypot(g.x2 - s.x1, g.y2 - s.y1) <= 0.08)
        );
        if (dup) {
          dupIds.add(bm.beam_id);
          issues.push({ code: "CHK-DUP", severity: "error", id: bm.beam_id, title: `Dầm ${bm.label} trùng vị trí với ${dup.label}`, detail: "Trùng thanh gây nhân đôi tải bản thân & độ cứng FEM.", fixable: Boolean(bm.is_secondary) });
        } else {
          seen.push({ label: bm.label, x1: g.x1, y1: g.y1, x2: g.x2, y2: g.y2 });
        }
      });
      geoms.forEach(({ bm, g }) => {
        if (dupIds.has(bm.beam_id)) return;

        if (Math.abs(g.x2 - g.x1) > 0.12 && Math.abs(g.y2 - g.y1) > 0.12) {
          femReasons.push(`Dầm xiên ${bm.label} — khuyến nghị dùng FEM 3D (6 DOF).`);
        }

        const ends = [{ x: g.x1, y: g.y1 }, { x: g.x2, y: g.y2 }].map((ep, idx) => {
          const hc = cols.find(c => ep.x >= c.x0_m - 0.06 && ep.x <= c.x1_m + 0.06 && ep.y >= c.y0_m - 0.06 && ep.y <= c.y1_m + 0.06);
          if (hc) return { kind: "col", lbl: hc.id, gap: 0, ep };
          let bd = 1e9, bl = "";
          geoms.forEach(({ bm: ob, g: og }) => {
            if (ob.beam_id === bm.beam_id || dupIds.has(ob.beam_id)) return;
            const pr = ptDistSegProj(ep.x, ep.y, og.x1, og.y1, og.x2, og.y2);
            if (pr.dist < bd) { bd = pr.dist; bl = ob.label; }
          });
          cols.forEach(c => {
            const dc = Math.hypot(ep.x - c.x_center_m, ep.y - c.y_center_m);
            if (dc < bd) { bd = dc; bl = c.id; }
          });
          if (bd <= 0.14) return { kind: "beam", lbl: bl, gap: bd, ep };
          if (bd <= 0.28) return { kind: "gap", lbl: bl, gap: bd, ep, idx: idx + 1 };
          return { kind: "free", lbl: "", gap: bd, ep };
        });

        ends.forEach((es, i) => {
          if (es.kind === "gap") {
            issues.push({
              code: "CHK-GAP", severity: "error", id: bm.beam_id,
              title: `Đầu ${i + 1} dầm ${bm.label} hở gối ${Math.round(es.gap * 1000)}mm (gần ${es.lbl})`,
              detail: "Bấm 'Tự hàn nút (Auto-Weld)' để nối khít vào gối đỡ trước khi giải FEM.",
              fixable: Boolean(bm.is_secondary)
            });
          }
        });
        if (ends[0].kind === "free" && ends[1].kind === "free") {
          issues.push({ code: "CHK-FLOAT", severity: "error", id: bm.beam_id, title: `Dầm ${bm.label} lơ lửng không gối tựa`, detail: "Cả 2 đầu không chạm cột hay dầm đỡ nào.", fixable: false });
        }

        const nFree = ends.filter(e => e.kind === "free").length;
        const isCons = (bm.beam_type === "Dầm console") || (nFree === 1 && ends.some(e => e.kind === "col" || e.kind === "beam"));
        if (isCons) {
          femReasons.push(`Dầm console ${bm.label} — kiểm tra mô-men âm & xoắn bằng FEM 3D chính xác hơn.`);
          const root = (ends[0].kind === "col" || ends[0].kind === "beam") ? ends[0] : (ends[1].kind === "col" || ends[1].kind === "beam" ? ends[1] : null);
          if (root && root.kind !== "col") {
            const hasBack = geoms.some(({ bm: ob, g: og }) => ob.beam_id !== bm.beam_id && hasCollinearBackspanJS(g, og, root.ep.x, root.ep.y));
            if (!hasBack) {
              issues.push({
                code: "CHK-CONS", severity: "warning", id: bm.beam_id,
                title: `Dầm console ${bm.label} thiếu đối trọng phía sau`,
                detail: "Ngàm vào giữa dầm biên dễ gây xoắn dầm biên đỡ — nên kéo dầm ăn vào nhịp trong hoặc đặt tại cột.",
                fixable: false
              });
            }
          }
        }
        const bmRel = String(bm.end_release || "semi_fixed");
        if (isCons && bmRel === "pin_pin") {
          issues.push({
            code: "CHK-REL-INSTAB", severity: "error", id: bm.beam_id,
            title: `Dầm console ${bm.label} gán Khớp 2 đầu (biến hình cơ cấu!)`,
            detail: "Không thể giải phóng mô-men gối ngàm của dầm 1 đầu tự do — đổi về Console trong Inspector.",
            fixable: false
          });
        } else if (bm.is_secondary && !isCons && bmRel === "fixed_fixed" && ends[0].kind === "beam" && ends[1].kind === "beam") {
          issues.push({
            code: "CHK-REL-TORSION", severity: "warning", id: bm.beam_id,
            title: `Dầm phụ ${bm.label} gán Ngàm 2 đầu vào dầm đỡ (nguy cơ xoắn)`,
            detail: "Khuyến nghị chuyển sang Khớp 2 đầu (Pin-Pin) để tránh gây xoắn dầm biên.",
            fixable: false
          });
        }
        if (bm.beam_type === "Dầm chuyển (đỡ cột)") {
          const reqH = Math.max(450, Math.ceil((g.lenM * 1000.0 / 8.0) / 50.0) * 50);
          if (bm.h_mm < reqH) {
            issues.push({
              code: "CHK-TRANS", severity: "warning", id: bm.beam_id,
              title: `Dầm chuyển ${bm.label} (${bm.b_mm}×${bm.h_mm}) mỏng hơn khuyến nghị`,
              detail: `Đỡ cột trên nhịp L=${g.lenM.toFixed(2)}m nên chọn h ≥ ${reqH} mm.`,
              fixable: false
            });
          }
          femReasons.push(`Có Dầm chuyển đỡ cột (${bm.label}) — khuyến nghị giải FEM 3D.`);
        }
      });
    } else if (state.mode === "slabs") {
      const sBeams = state.supportBeams || [];
      (state.panels || []).forEach(p => {
        if (!p.active) return;
        if (p.kind === "custom_slab" && Array.isArray(p.points) && p.points.length >= 3) {
          let freeEdges = 0;
          for (let i = 0; i < p.points.length; i++) {
            const a = p.points[i], b = p.points[(i + 1) % p.points.length];
            const elen = Math.hypot(b[0] - a[0], b[1] - a[1]);
            if (elen < 0.8) continue;
            const mx = 0.5 * (a[0] + b[0]), my = 0.5 * (a[1] + b[1]);
            const sup = sBeams.some(sb => ptDistSegProj(mx, my, sb.x1_m, sb.y1_m, sb.x2_m, sb.y2_m).dist <= 0.25);
            if (!sup) freeEdges += 1;
          }
          if (freeEdges >= 2) {
            issues.push({
              code: "CHK-SLAB-FREE", severity: "warning", id: p.id,
              title: `Sàn 4 điểm ${p.panel_tag} có ${freeEdges} cạnh chưa có dầm đỡ`,
              detail: "Cạnh tự do không truyền tải đầy đủ về khung dầm FEM — hãy bổ sung dầm ở Tab 2.",
              fixable: false
            });
          }
        }
        if (p.is_smaller_than_prelim) {
          issues.push({
            code: "CHK-SLAB-H", severity: "warning", id: p.id,
            title: `${p.panel_tag}: dày h=${p.h_mm}mm < sơ bộ ${p.rec_h_mm}mm`,
            detail: "Nguy cơ võng vượt giới hạn SLS L/250 theo TCVN 5574:2018.",
            fixable: false
          });
        }
      });
    }

    const uniqReasons = Array.from(new Set(femReasons));
    return {
      issues,
      errorCount: issues.filter(i => i.severity === "error").length,
      warnCount: issues.filter(i => i.severity === "warning").length,
      fixableCount: issues.filter(i => i.fixable).length,
      femAdvice: uniqReasons.length ? "3D_RECOMMENDED" : "2D_OK",
      femReasons: uniqReasons
    };
  }

  function autoWeldBeamsJS(state, tolM) {
    const tol = tolM || 0.28;
    const cols = state.supportColumns || [];
    let welded = 0, removed = 0;
    const beams = state.beams || [];
    const effMap = new Map();
    beams.forEach(ob => {
      if (!ob.active) return;
      const og = window.StructBeamLayer
        ? window.StructBeamLayer.computeBeamGeom(ob, state)
        : { x1: ob.x1_m, y1: ob.y1_m, x2: ob.x2_m, y2: ob.y2_m };
      effMap.set(ob.beam_id, og);
    });

    const kept = [];
    const seen = [];
    beams.forEach(bm => {
      if (!bm.is_secondary) {
        kept.push(bm);
        if (bm.active) {
          const og = effMap.get(bm.beam_id) || { x1: bm.x1_m, y1: bm.y1_m, x2: bm.x2_m, y2: bm.y2_m };
          seen.push({ x1: og.x1, y1: og.y1, x2: og.x2, y2: og.y2 });
        }
        return;
      }
      const lenM = Math.hypot(bm.x2_m - bm.x1_m, bm.y2_m - bm.y1_m);
      if (lenM < 0.15) { removed += 1; return; }
      const isDup = seen.some(s =>
        (Math.hypot(bm.x1_m - s.x1, bm.y1_m - s.y1) <= 0.08 && Math.hypot(bm.x2_m - s.x2, bm.y2_m - s.y2) <= 0.08) ||
        (Math.hypot(bm.x1_m - s.x2, bm.y1_m - s.y2) <= 0.08 && Math.hypot(bm.x2_m - s.x1, bm.y2_m - s.y1) <= 0.08)
      );
      if (isDup) { removed += 1; return; }
      seen.push({ x1: bm.x1_m, y1: bm.y1_m, x2: bm.x2_m, y2: bm.y2_m });
      kept.push(bm);
    });
    state.beams = kept;

    kept.forEach(bm => {
      if (!bm.active || !bm.is_secondary) return;
      [false, true].forEach(isEnd => {
        const px = isEnd ? bm.x2_m : bm.x1_m;
        const py = isEnd ? bm.y2_m : bm.y1_m;
        const alreadyCol = cols.some(c => px >= c.x0_m - 0.05 && px <= c.x1_m + 0.05 && py >= c.y0_m - 0.05 && py <= c.y1_m + 0.05);
        if (alreadyCol) return;
        let bd = tol, snap = null;
        cols.forEach(c => {
          const dc = Math.hypot(px - c.x_center_m, py - c.y_center_m);
          if (dc > 0.01 && dc <= bd) { bd = dc; snap = { x: Number(c.x_center_m.toFixed(3)), y: Number(c.y_center_m.toFixed(3)) }; }
        });
        if (!snap) {
          kept.forEach(ob => {
            if (!ob.active || ob.beam_id === bm.beam_id) return;
            const og = effMap.get(ob.beam_id) || { x1: ob.x1_m, y1: ob.y1_m, x2: ob.x2_m, y2: ob.y2_m };
            const pr = ptDistSegProj(px, py, og.x1, og.y1, og.x2, og.y2);
            if (pr.dist > 0.01 && pr.dist <= bd) { bd = pr.dist; snap = { x: Number(pr.qx.toFixed(3)), y: Number(pr.qy.toFixed(3)) }; }
          });
        }
        if (snap) {
          if (isEnd) { bm.x2_m = snap.x; bm.y2_m = snap.y; }
          else { bm.x1_m = snap.x; bm.y1_m = snap.y; }
          welded += 1;
        }
      });
    });
    return { weldedCount: welded, removedCount: removed };
  }


  function alignSecLineToGrid(og, gxArr, gyArr) {
    let ax1 = Number(og.x1), ay1 = Number(og.y1), ax2 = Number(og.x2), ay2 = Number(og.y2);
    if (Math.abs(ay2 - ay1) <= 0.03 && gyArr.length) {
      const my = 0.5 * (ay1 + ay2);
      const nearGy = gyArr.find(gy => Math.abs(my - gy) <= 0.22);
      if (nearGy !== undefined) { ay1 = Number(nearGy); ay2 = Number(nearGy); }
    }
    if (Math.abs(ax2 - ax1) <= 0.03 && gxArr.length) {
      const mx = 0.5 * (ax1 + ax2);
      const nearGx = gxArr.find(gx => Math.abs(mx - gx) <= 0.22);
      if (nearGx !== undefined) { ax1 = Number(nearGx); ax2 = Number(nearGx); }
    }
    return { x1: ax1, y1: ay1, x2: ax2, y2: ay2 };
  }

  function resolveAnalyticalBeamEndpoints(bm, g, cols, rawGeoms, state) {
    const gxArr = (state && state.gridX) ? state.gridX : [];
    const gyArr = (state && state.gridY) ? state.gridY : [];
    const hasColNear = (x, y, maxD) => (cols || []).some(c => Math.hypot(x - c.x_center_m, y - c.y_center_m) <= maxD);

    if (!bm.is_secondary) {
      // Chuẩn ETABS: dầm chính/dọc lưới trục giữ thẳng hàng & trực giao tuyệt đối trên hệ trục giải tích
      return {
        x1: Number(bm.x1_m),
        y1: Number(bm.y1_m),
        x2: Number(bm.x2_m),
        y2: Number(bm.y2_m),
        c1: hasColNear(bm.x1_m, bm.y1_m, 0.42),
        c2: hasColNear(bm.x2_m, bm.y2_m, 0.42)
      };
    }

    const selfAl = alignSecLineToGrid(g, gxArr, gyArr);
    const snapSecEnd = (x, y) => {
      let bestG = null, bestGD = 0.28;
      for (const gx of gxArr) {
        for (const gy of gyArr) {
          const d = Math.hypot(x - gx, y - gy);
          if (d <= bestGD) { bestGD = d; bestG = { x: Number(gx), y: Number(gy) }; }
        }
      }
      if (bestG) return { x: bestG.x, y: bestG.y, isCol: hasColNear(bestG.x, bestG.y, 0.42) };

      let bestD = 0.25, bestP = null;
      for (const item of (rawGeoms || [])) {
        if (item.bm.beam_id === bm.beam_id) continue;
        const ob = item.bm;
        const ol = ob.is_secondary
          ? alignSecLineToGrid(item.g, gxArr, gyArr)
          : { x1: Number(ob.x1_m), y1: Number(ob.y1_m), x2: Number(ob.x2_m), y2: Number(ob.y2_m) };
        const pr = ptDistSegProj(x, y, ol.x1, ol.y1, ol.x2, ol.y2);
        if (pr.dist <= bestD) {
          bestD = pr.dist;
          bestP = { x: Number(pr.qx.toFixed(3)), y: Number(pr.qy.toFixed(3)), isCol: false };
        }
      }
      return bestP || { x: Number(x), y: Number(y), isCol: false };
    };

    const e1 = snapSecEnd(selfAl.x1, selfAl.y1);
    const e2 = snapSecEnd(selfAl.x2, selfAl.y2);
    return { x1: e1.x, y1: e1.y, x2: e2.x, y2: e2.y, c1: e1.isCol, c2: e2.isCol };
  }

  function renderAnalyticalOverlaySVG(state, worldToSvg) {
    if (!state.analyticalView) return "";
    let out = [`<g class="cad-analytical-overlay" pointer-events="none">`];
    const lineCol = state.dark ? "#38bdf8" : "#0284c7";
    const yieldCol = state.dark ? "rgba(250,204,21,0.78)" : "rgba(217,119,6,0.82)";

    if (state.mode === "beams") {
      const cols = state.supportColumns || [];
      const activeBms = (state.beams || []).filter(b => b.active);
      const rawGeoms = activeBms.map(bm => ({
        bm,
        g: window.StructBeamLayer
          ? window.StructBeamLayer.computeBeamGeom(bm, state)
          : { x1: bm.x1_m, y1: bm.y1_m, x2: bm.x2_m, y2: bm.y2_m }
      }));

      // 1. Tính nút giải tích hội tụ chuẩn ETABS (dầm biên hội tụ tâm cột, đầu console chụm đúng tim dầm môi)
      const resolvedList = rawGeoms.map(({ bm, g }) => ({
        bm,
        g,
        an: resolveAnalyticalBeamEndpoints(bm, g, cols, rawGeoms, state)
      }));

      const jointMap = new Map();
      const registerJoint = (xM, yM, isFloating, isColJoint) => {
        const key = `${Math.round(xM * 20)}_${Math.round(yM * 20)}`;
        const prev = jointMap.get(key);
        if (!prev) {
          jointMap.set(key, { xM, yM, floating: Boolean(isFloating), col: Boolean(isColJoint) });
        } else {
          if (isColJoint) prev.col = true;
          if (!isFloating) prev.floating = false;
        }
      };

      resolvedList.forEach(({ bm, g, an }) => {
        const p1 = worldToSvg(an.x1, an.y1), p2 = worldToSvg(an.x2, an.y2);
        const gp1 = worldToSvg(g.x1, g.y1), gp2 = worldToSvg(g.x2, g.y2);
        const col = bm.is_floating ? "#ef4444" : (bm.beam_type === "Dầm console" ? "#c084fc" : (bm.beam_type === "Dầm chuyển (đỡ cột)" ? "#facc15" : lineCol));

        // Vẽ nét Rigid End Offset mờ khi tim giải tích dịch về nút hội tụ
        if (Math.hypot(p1.x - gp1.x, p1.y - gp1.y) > 2.5) {
          out.push(`<line x1="${gp1.x}" y1="${gp1.y}" x2="${p1.x}" y2="${p1.y}" stroke="#facc15" stroke-opacity="0.55" stroke-width="1.3" stroke-dasharray="3 2"/>`);
        }
        if (Math.hypot(p2.x - gp2.x, p2.y - gp2.y) > 2.5) {
          out.push(`<line x1="${gp2.x}" y1="${gp2.y}" x2="${p2.x}" y2="${p2.y}" stroke="#facc15" stroke-opacity="0.55" stroke-width="1.3" stroke-dasharray="3 2"/>`);
        }

        // Đường tim thanh giải tích FEM hội tụ
        out.push(`<line x1="${p1.x}" y1="${p1.y}" x2="${p2.x}" y2="${p2.y}" stroke="${col}" stroke-width="2.5"/>`);

        // Ký hiệu giải phóng mô-men Khớp (○) chuẩn ETABS/SAP2000 cho dầm gán Pin-Pin
        const rel = String(bm.end_release || "semi_fixed");
        const segPx = Math.hypot(p2.x - p1.x, p2.y - p1.y);
        if (rel === "pin_pin" && segPx >= 26) {
          const ux = (p2.x - p1.x) / segPx, uy = (p2.y - p1.y) / segPx;
          const offR = Math.min(17, Math.max(11, segPx * 0.16));
          const h1x = p1.x + ux * offR, h1y = p1.y + uy * offR;
          const h2x = p2.x - ux * offR, h2y = p2.y - uy * offR;
          out.push(`<circle class="fem-release-dot" cx="${h1x}" cy="${h1y}" r="3.1" fill="${state.dark ? '#080f1c' : '#ffffff'}" stroke="#fb923c" stroke-width="1.7"/>`);
          out.push(`<circle class="fem-release-dot" cx="${h2x}" cy="${h2y}" r="3.1" fill="${state.dark ? '#080f1c' : '#ffffff'}" stroke="#fb923c" stroke-width="1.7"/>`);
        }

        registerJoint(an.x1, an.y1, bm.is_floating, an.c1);
        registerJoint(an.x2, an.y2, bm.is_floating, an.c2);
      });

      const gxArr = state.gridX || [0, state.widthM || 4.5];
      const gyArr = state.gridY || [0, state.lengthM || 16.5];
      cols.forEach(c => {
        const cx = Number(c.x_center_m), cy = Number(c.y_center_m);
        let bestG = null, bestD = 0.42;
        for (const gx of gxArr) {
          for (const gy of gyArr) {
            const d = Math.hypot(cx - gx, cy - gy);
            if (d <= bestD) { bestD = d; bestG = { x: Number(gx), y: Number(gy) }; }
          }
        }
        if (bestG) {
          registerJoint(bestG.x, bestG.y, false, true);
          const pg = worldToSvg(bestG.x, bestG.y);
          const pc = worldToSvg(cx, cy);
          if (Math.hypot(pc.x - pg.x, pc.y - pg.y) > 2.0) {
            out.push(`<line class="fem-col-rigid-offset" x1="${pg.x}" y1="${pg.y}" x2="${pc.x}" y2="${pc.y}" stroke="#facc15" stroke-opacity="0.82" stroke-width="1.5" stroke-dasharray="3 2"/>`);
            out.push(`<circle class="fem-col-phys-center" cx="${pc.x}" cy="${pc.y}" r="2.6" fill="none" stroke="#facc15" stroke-width="1.4"/>`);
          }
        } else {
          registerJoint(cx, cy, false, true);
        }
      });

      // Vẽ duy nhất 1 nút hội tụ FEM tại mỗi giao điểm (không trùng lặp chấm)
      jointMap.forEach(j => {
        const pj = worldToSvg(j.xM, j.yM);
        if (j.col) {
          out.push(`<circle cx="${pj.x}" cy="${pj.y}" r="6.6" fill="none" stroke="#facc15" stroke-width="2.0"/>`);
        }
        out.push(`<circle class="fem-converged-joint" cx="${pj.x}" cy="${pj.y}" r="4.0" fill="${j.floating ? '#ef4444' : '#22c55e'}" stroke="#0f172a" stroke-width="1.2"/>`);
      });
      // Chú giải gọn tránh nhầm lẫn giữa ● Nút FEM hội tụ và ○ Khớp giải phóng mô-men (M=0)
      const pLeg = worldToSvg(0, 0);
      const legBg = state.dark ? "rgba(8,15,28,0.88)" : "rgba(255,255,255,0.92)";
      const legTxt = state.dark ? "#e2e8f0" : "#0f172a";
      const lx = pLeg.x - 10, ly = Math.min(pLeg.y, worldToSvg(state.widthM || 4.5, state.lengthM || 16.5).y) - 34;
      out.push(`<g class="fem-analytical-legend">
        <rect x="${lx}" y="${ly}" width="268" height="20" rx="4" fill="${legBg}" stroke="#38bdf8" stroke-width="0.9"/>
        <circle cx="${lx + 11}" cy="${ly + 10}" r="3.6" fill="#22c55e" stroke="#0f172a" stroke-width="1"/>
        <text x="${lx + 19}" y="${ly + 13}" fill="${legTxt}" font-size="8.2" font-weight="700">Nút FEM</text>
        <circle cx="${lx + 72}" cy="${ly + 10}" r="3.0" fill="${state.dark ? '#080f1c' : '#fff'}" stroke="#fb923c" stroke-width="1.6"/>
        <text x="${lx + 80}" y="${ly + 13}" fill="${legTxt}" font-size="8.2" font-weight="700">Khớp M=0 (Pin)</text>
        <line x1="${lx + 162}" y1="${ly + 10}" x2="${lx + 178}" y2="${ly + 10}" stroke="#facc15" stroke-width="1.5" stroke-dasharray="3 2"/>
        <text x="${lx + 183}" y="${ly + 13}" fill="${legTxt}" font-size="8.2" font-weight="700">Rigid Offset</text>
      </g>`);
    } else if (state.mode === "slabs") {
      (state.panels || []).forEach(p => {
        if (!p.active || p.mode === "Trống" || p.kind === "custom_slab") return;
        const x0 = Number(p.x0_m), y0 = Number(p.y0_m), x1 = Number(p.x1_m), y1 = Number(p.y1_m);
        const lx = Math.abs(x1 - x0), ly = Math.abs(y1 - y0);
        if (lx < 0.25 || ly < 0.25) return;
        const c00 = worldToSvg(x0, y0), c10 = worldToSvg(x1, y0), c11 = worldToSvg(x1, y1), c01 = worldToSvg(x0, y1);
        if (p.kind === "balcony") {
          const midA = worldToSvg(0.5 * (x0 + x1), 0.5 * (y0 + y1));
          out.push(`<circle cx="${midA.x}" cy="${midA.y}" r="3.5" fill="${yieldCol}"/>`);
        } else if (p.work_code === "1_way_x") {
          const m1 = worldToSvg(0.5 * (x0 + x1), y0), m2 = worldToSvg(0.5 * (x0 + x1), y1);
          out.push(`<line x1="${m1.x}" y1="${m1.y}" x2="${m2.x}" y2="${m2.y}" stroke="${yieldCol}" stroke-width="1.6" stroke-dasharray="5 3"/>`);
        } else if (p.work_code === "1_way_y") {
          const m1 = worldToSvg(x0, 0.5 * (y0 + y1)), m2 = worldToSvg(x1, 0.5 * (y0 + y1));
          out.push(`<line x1="${m1.x}" y1="${m1.y}" x2="${m2.x}" y2="${m2.y}" stroke="${yieldCol}" stroke-width="1.6" stroke-dasharray="5 3"/>`);
        } else {
          if (lx >= ly) {
            const h = 0.5 * ly;
            const k1 = worldToSvg(x0 + h, y0 + h), k2 = worldToSvg(x1 - h, y0 + h);
            out.push(`<line x1="${c00.x}" y1="${c00.y}" x2="${k1.x}" y2="${k1.y}" stroke="${yieldCol}" stroke-width="1.5"/>`);
            out.push(`<line x1="${c01.x}" y1="${c01.y}" x2="${k1.x}" y2="${k1.y}" stroke="${yieldCol}" stroke-width="1.5"/>`);
            out.push(`<line x1="${c10.x}" y1="${c10.y}" x2="${k2.x}" y2="${k2.y}" stroke="${yieldCol}" stroke-width="1.5"/>`);
            out.push(`<line x1="${c11.x}" y1="${c11.y}" x2="${k2.x}" y2="${k2.y}" stroke="${yieldCol}" stroke-width="1.5"/>`);
            out.push(`<line x1="${k1.x}" y1="${k1.y}" x2="${k2.x}" y2="${k2.y}" stroke="${yieldCol}" stroke-width="1.7"/>`);
          } else {
            const h = 0.5 * lx;
            const k1 = worldToSvg(x0 + h, y0 + h), k2 = worldToSvg(x0 + h, y1 - h);
            out.push(`<line x1="${c00.x}" y1="${c00.y}" x2="${k1.x}" y2="${k1.y}" stroke="${yieldCol}" stroke-width="1.5"/>`);
            out.push(`<line x1="${c10.x}" y1="${c10.y}" x2="${k1.x}" y2="${k1.y}" stroke="${yieldCol}" stroke-width="1.5"/>`);
            out.push(`<line x1="${c01.x}" y1="${c01.y}" x2="${k2.x}" y2="${k2.y}" stroke="${yieldCol}" stroke-width="1.5"/>`);
            out.push(`<line x1="${c11.x}" y1="${c11.y}" x2="${k2.x}" y2="${k2.y}" stroke="${yieldCol}" stroke-width="1.5"/>`);
            out.push(`<line x1="${k1.x}" y1="${k1.y}" x2="${k2.x}" y2="${k2.y}" stroke="${yieldCol}" stroke-width="1.7"/>`);
          }
        }
      });
    } else if (state.mode === "columns") {
      (state.columns || []).forEach(c => {
        if (!c.active || !window.StructColLayer) return;
        const g = window.StructColLayer.computeColGeom(c, state);
        const pc = worldToSvg(g.xc, g.yc);
        const pg = worldToSvg(c.x_grid_m, c.y_grid_m);
        out.push(`<circle cx="${pc.x}" cy="${pc.y}" r="7" fill="none" stroke="${c.fem_status === 'off_grid_main' || c.fem_status === 'planted_on_slab' ? '#ef4444' : '#22c55e'}" stroke-width="2"/>`);
        if (Math.hypot(pc.x - pg.x, pc.y - pg.y) > 2) {
          out.push(`<line x1="${pg.x}" y1="${pg.y}" x2="${pc.x}" y2="${pc.y}" stroke="#facc15" stroke-width="1.8"/>`);
        }
      });
    }
    if ((state.mode === "walls" || state.mode === "stairs" || state.mode === "substructure") && window.StructAuxCadLayer) {
      out.push(window.StructAuxCadLayer.renderAuxAnalyticalSVG(state, worldToSvg));
    }
    out.push(`</g>`);
    return out.join("");
  }

  window.CadOsnapTools = {
    runCadCheckModelJS,
    autoWeldBeamsJS,
    resolveAnalyticalBeamEndpoints,
    renderAnalyticalOverlaySVG,
    OSNAP_META,
    computeBeamRectBBox,
    computePlanExtents,
    renderGridAnd3LayerDimsSVG,
    computeUserDimGeometry,
    renderUserDimsSVG,
    computeOsnap,
    applyOrtho,
    renderOsnapMarkerSVG,
    renderTransformPreviewSVG,
    bindTouchHandlers
  };
})();
