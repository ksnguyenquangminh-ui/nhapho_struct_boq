(function() {
  "use strict";

  function parseDynamicInputVectorM(rawText, basePt, hoverPt, orthoOn) {
    const s = String(rawText || "").trim().replace(/\s+/g, "");
    if (!s) return null;
    if (s.includes(",")) {
      const body = s.startsWith("@") ? s.slice(1) : s;
      const parts = body.split(",");
      if (parts.length !== 2) return null;
      const dxMm = parseFloat(parts[0]), dyMm = parseFloat(parts[1]);
      if (!Number.isFinite(dxMm) || !Number.isFinite(dyMm)) return null;
      return { dxM: Number((dxMm / 1000.0).toFixed(4)), dyM: Number((dyMm / 1000.0).toFixed(4)) };
    }
    const body = s.startsWith("@") ? s.slice(1) : s;
    const distMm = parseFloat(body);
    if (!Number.isFinite(distMm) || Math.abs(distMm) < 1.0) return null;

    let vx = (hoverPt ? hoverPt.xM : basePt.xM + 1.0) - basePt.xM;
    let vy = (hoverPt ? hoverPt.yM : basePt.yM) - basePt.yM;
    if (orthoOn) {
      if (Math.abs(vx) >= Math.abs(vy)) vy = 0.0;
      else vx = 0.0;
    }
    const vlen = Math.hypot(vx, vy);
    const ux = (vlen < 1e-6) ? 1.0 : (vx / vlen);
    const uy = (vlen < 1e-6) ? 0.0 : (vy / vlen);
    const dM = distMm / 1000.0;
    return { dxM: Number((ux * dM).toFixed(4)), dyM: Number((uy * dM).toFixed(4)) };
  }

  function isDynamicInputActive(state) {
    if (state.locked || state.notDrawn) return false;
    if (state.mode === "beams" && state.tool === "add" && state.beamDrawStart) return true;
    if (state.mode === "grid" && state.tool === "add" && state.gridDrawStart) return true;
    if ((state.tool === "move" || state.tool === "copy") && state.xformBase) return true;
    if (state.mode === "slabs" && state.tool === "draw_slab" && Array.isArray(state.slabPolyPts) && state.slabPolyPts.length > 0) return true;
    return false;
  }

  function boxesOverlap(ax0, ay0, ax1, ay1, bx0, by0, bx1, by1) {
    return (ax0 <= bx1 && ax1 >= bx0 && ay0 <= by1 && ay1 >= by0);
  }

  function boxInside(ax0, ay0, ax1, ay1, bx0, by0, bx1, by1) {
    return (ax0 >= bx0 && ax1 <= bx1 && ay0 >= by0 && ay1 <= by1);
  }

  function selectByMarquee(state, marquee) {
    if (!marquee || !marquee.w0 || !marquee.w1) return [];
    const isCrossing = (marquee.curX < marquee.startX);
    const x0 = Math.min(marquee.w0.xM, marquee.w1.xM);
    const x1 = Math.max(marquee.w0.xM, marquee.w1.xM);
    const y0 = Math.min(marquee.w0.yM, marquee.w1.yM);
    const y1 = Math.max(marquee.w0.yM, marquee.w1.yM);
    const ids = [];

    if (state.mode === "columns") {
      (state.columns || []).forEach(c => {
        if (!c.active || !window.StructColLayer) return;
        const g = window.StructColLayer.computeColGeom(c, state);
        const hit = isCrossing ? boxesOverlap(g.x0, g.y0, g.x1, g.y1, x0, y0, x1, y1) : boxInside(g.x0, g.y0, g.x1, g.y1, x0, y0, x1, y1);
        if (hit) ids.push(c.id);
      });
    } else if (state.mode === "beams") {
      (state.beams || []).forEach(bm => {
        if (!bm.active || !window.StructBeamLayer || !window.CadOsnapTools) return;
        const g = window.StructBeamLayer.computeBeamGeom(bm, state);
        const bb = window.CadOsnapTools.computeBeamRectBBox(g);
        const hit = isCrossing ? boxesOverlap(bb.x0, bb.y0, bb.x1, bb.y1, x0, y0, x1, y1) : boxInside(bb.x0, bb.y0, bb.x1, bb.y1, x0, y0, x1, y1);
        if (hit) ids.push(bm.beam_id);
      });
    } else if (state.mode === "slabs") {
      (state.panels || []).forEach(p => {
        if (!p.active) return;
        const hit = isCrossing
          ? boxesOverlap(p.x0_m, p.y0_m, p.x1_m, p.y1_m, x0, y0, x1, y1)
          : boxInside(p.x0_m, p.y0_m, p.x1_m, p.y1_m, x0, y0, x1, y1);
        if (hit) ids.push(p.id);
      });
    }

    if (ids.length === 1) {
      state.multiSelectedIds = [];
      state.selectedId = ids[0];
      if (state.mode === "slabs") state.selectedKind = "panel";
    } else if (ids.length >= 2) {
      state.multiSelectedIds = ids;
      state.selectedId = ids[0];
      if (state.mode === "slabs") state.selectedKind = "panel";
    } else {
      state.multiSelectedIds = [];
      state.selectedId = null;
      state.selectedKind = null;
    }
    return ids;
  }

  function toggleMultiSelectId(state, id, kind) {
    if (!id) return;
    let cur = Array.isArray(state.multiSelectedIds) ? state.multiSelectedIds.slice() : [];
    if (cur.length === 0 && state.selectedId && state.selectedId !== id) {
      cur.push(state.selectedId);
    }
    const idx = cur.indexOf(id);
    if (idx >= 0) cur.splice(idx, 1);
    else cur.push(id);

    if (cur.length >= 2) {
      state.multiSelectedIds = cur;
      state.selectedId = cur[cur.length - 1];
      if (kind) state.selectedKind = kind;
    } else if (cur.length === 1) {
      state.multiSelectedIds = [];
      state.selectedId = cur[0];
      if (kind) state.selectedKind = kind;
    } else {
      state.multiSelectedIds = [];
      state.selectedId = null;
      state.selectedKind = null;
    }
  }

  function deleteMultiSelected(state, helpers) {
    if (state.locked || state.notDrawn) return false;
    const ids = Array.isArray(state.multiSelectedIds) ? state.multiSelectedIds : [];
    if (ids.length < 2) return false;
    const idSet = new Set(ids);
    helpers.pushUndo();
    if (state.mode === "columns") {
      state.columns = (state.columns || []).filter(c => {
        if (!idSet.has(c.id)) return true;
        if (c.kind === "grid") { c.active = false; return true; }
        return false;
      });
    } else if (state.mode === "beams") {
      state.beams = (state.beams || []).filter(b => {
        if (!idSet.has(b.beam_id)) return true;
        if (!b.is_secondary) { b.active = false; return true; }
        return false;
      });
    } else if (state.mode === "slabs") {
      state.panels = (state.panels || []).filter(p => {
        if (!idSet.has(p.id)) return true;
        if (p.kind === "custom_slab") return false;
        p.active = false;
        if (p.kind === "balcony") {
          p.cantilever_m = 0.0;
          if (window.StructSlabLayer) window.StructSlabLayer.recomputeBalconyGeom(p, state);
        } else {
          p.mode = "Trống";
        }
        return true;
      });
    }
    state.multiSelectedIds = [];
    state.selectedId = null;
    state.selectedKind = null;
    state.dirty = true;
    helpers.renderAll();
    return true;
  }

  function applyMatchProperties(state, srcId, dstId, helpers) {
    if (!srcId || !dstId || srcId === dstId) return false;
    if (state.mode === "columns") {
      const s = (state.columns || []).find(c => c.id === srcId && c.active);
      const d = (state.columns || []).find(c => c.id === dstId && c.active);
      if (!s || !d) return false;
      helpers.pushUndo();
      d.b_mm = s.b_mm; d.h_mm = s.h_mm; d.orientation_deg = s.orientation_deg;
      state.selectedId = d.id;
      state.dirty = true;
      helpers.renderAll();
      return true;
    }
    if (state.mode === "beams") {
      const s = (state.beams || []).find(b => b.beam_id === srcId && b.active);
      const d = (state.beams || []).find(b => b.beam_id === dstId && b.active);
      if (!s || !d) return false;
      helpers.pushUndo();
      d.b_mm = s.b_mm; d.h_mm = s.h_mm;
      if (d.is_secondary || ["Dầm chính", "Dầm dọc", "Dầm phụ"].includes(s.beam_type)) d.beam_type = s.beam_type;
      if (!d.is_secondary) d.position_role = s.position_role;
      if (s.end_release) d.end_release = s.end_release;
      state.selectedId = d.beam_id;
      state.dirty = true;
      helpers.renderAll();
      return true;
    }
    if (state.mode === "slabs") {
      const s = (state.panels || []).find(p => p.id === srcId && p.active);
      const d = (state.panels || []).find(p => p.id === dstId);
      if (!s || !d) return false;
      helpers.pushUndo();
      d.h_mm = s.h_mm;
      d.func_label = s.func_label;
      if (s.kind !== "balcony" && d.kind !== "balcony") {
        d.mode = s.mode;
        d.active = (d.mode !== "Trống");
      }
      state.selectedKind = "panel";
      state.selectedId = d.id;
      state.dirty = true;
      helpers.renderAll();
      return true;
    }
    return false;
  }

  function computeOffsetBeamCoords(srcBm, distMm, sidePt, state) {
    const g = window.StructBeamLayer
      ? window.StructBeamLayer.computeBeamGeom(srcBm, state)
      : { x1: srcBm.x1_m, y1: srcBm.y1_m, x2: srcBm.x2_m, y2: srcBm.y2_m };
    const dx = g.x2 - g.x1, dy = g.y2 - g.y1;
    const len = Math.hypot(dx, dy);
    const dM = Math.abs(Number(distMm || 0)) / 1000.0;
    if (len < 0.15 || dM < 0.05) return null;
    const nx = -dy / len, ny = dx / len;
    const mx = 0.5 * (g.x1 + g.x2), my = 0.5 * (g.y1 + g.y2);
    const sign = (((sidePt.xM - mx) * nx + (sidePt.yM - my) * ny) >= 0) ? 1.0 : -1.0;
    return {
      x1_m: Number((g.x1 + nx * dM * sign).toFixed(3)),
      y1_m: Number((g.y1 + ny * dM * sign).toFixed(3)),
      x2_m: Number((g.x2 + nx * dM * sign).toFixed(3)),
      y2_m: Number((g.y2 + ny * dM * sign).toFixed(3)),
      lenM: Number(len.toFixed(2))
    };
  }

  function lineSegIntersect(ax1, ay1, ax2, ay2, bx1, by1, bx2, by2) {
    const adx = ax2 - ax1, ady = ay2 - ay1;
    const bdx = bx2 - bx1, bdy = by2 - by1;
    const denom = adx * bdy - ady * bdx;
    if (Math.abs(denom) < 1e-8) return null;
    const rx = bx1 - ax1, ry = by1 - ay1;
    const t = (rx * bdy - ry * bdx) / denom;
    const u = (rx * ady - ry * adx) / denom;
    if (u >= -0.02 && u <= 1.02) {
      return { t, u, ix: Number((ax1 + t * adx).toFixed(3)), iy: Number((ay1 + t * ady).toFixed(3)) };
    }
    return null;
  }

  function trimOrExtendBeam(bm, clickPt, state) {
    if (!bm || !bm.active || !bm.is_secondary) return false;
    const x1 = bm.x1_m, y1 = bm.y1_m, x2 = bm.x2_m, y2 = bm.y2_m;
    const segLen = Math.hypot(x2 - x1, y2 - y1);
    if (segLen < 0.15) return false;
    const modifyEnd = (Math.hypot(clickPt.xM - x1, clickPt.yM - y1) <= Math.hypot(clickPt.xM - x2, clickPt.yM - y2)) ? 0 : 1;
    const others = (state.beams || []).filter(ob => ob.active && ob.beam_id !== bm.beam_id).map(ob =>
      window.StructBeamLayer ? window.StructBeamLayer.computeBeamGeom(ob, state) : { x1: ob.x1_m, y1: ob.y1_m, x2: ob.x2_m, y2: ob.y2_m }
    );

    // 1. Ưu tiên Trim đầu thừa
    let trimBest = null;
    others.forEach(og => {
      const hit = lineSegIntersect(x1, y1, x2, y2, og.x1, og.y1, og.x2, og.y2);
      if (!hit || hit.t <= 0.04 || hit.t >= 0.96) return;
      const dEnd = (modifyEnd === 0 ? hit.t : (1.0 - hit.t)) * segLen;
      const remL = (modifyEnd === 0 ? (1.0 - hit.t) : hit.t) * segLen;
      if (remL >= 0.25 && (!trimBest || dEnd < trimBest.d)) trimBest = { d: dEnd, ix: hit.ix, iy: hit.iy };
    });
    if (trimBest) {
      if (modifyEnd === 0) { bm.x1_m = trimBest.ix; bm.y1_m = trimBest.iy; }
      else { bm.x2_m = trimBest.ix; bm.y2_m = trimBest.iy; }
      return true;
    }

    // 2. Extend đầu hụt tới dầm đỡ gần nhất (≤ 6.0m)
    let extBest = null;
    others.forEach(og => {
      const hit = lineSegIntersect(x1, y1, x2, y2, og.x1, og.y1, og.x2, og.y2);
      if (!hit) return;
      if (modifyEnd === 0 && hit.t < -0.005) {
        const d = Math.abs(hit.t) * segLen;
        if (d <= 6.0 && (!extBest || d < extBest.d)) extBest = { d, ix: hit.ix, iy: hit.iy };
      } else if (modifyEnd === 1 && hit.t > 1.005) {
        const d = (hit.t - 1.0) * segLen;
        if (d <= 6.0 && (!extBest || d < extBest.d)) extBest = { d, ix: hit.ix, iy: hit.iy };
      }
    });
    if (extBest) {
      if (modifyEnd === 0) { bm.x1_m = extBest.ix; bm.y1_m = extBest.iy; }
      else { bm.x2_m = extBest.ix; bm.y2_m = extBest.iy; }
      return true;
    }
    return false;
  }

  function splitBeamAtClick(bm, clickPt, state) {
    if (!bm || !bm.active || !bm.is_secondary) return false;
    const x1 = bm.x1_m, y1 = bm.y1_m, x2 = bm.x2_m, y2 = bm.y2_m;
    const dx = x2 - x1, dy = y2 - y1;
    const segLen = Math.hypot(dx, dy);
    if (segLen < 0.50) return false;

    const others = (state.beams || []).filter(ob => ob.active && ob.beam_id !== bm.beam_id).map(ob =>
      window.StructBeamLayer ? window.StructBeamLayer.computeBeamGeom(ob, state) : { x1: ob.x1_m, y1: ob.y1_m, x2: ob.x2_m, y2: ob.y2_m }
    );
    let bestPt = null;
    others.forEach(og => {
      const hit = lineSegIntersect(x1, y1, x2, y2, og.x1, og.y1, og.x2, og.y2);
      if (!hit) return;
      if (hit.t * segLen >= 0.25 && (1.0 - hit.t) * segLen >= 0.25) {
        const dc = Math.hypot(clickPt.xM - hit.ix, clickPt.yM - hit.iy);
        if (!bestPt || dc < bestPt.d) bestPt = { d: dc, sx: hit.ix, sy: hit.iy };
      }
    });

    let sx, sy;
    if (bestPt) {
      sx = bestPt.sx; sy = bestPt.sy;
    } else {
      const tP = ((clickPt.xM - x1) * dx + (clickPt.yM - y1) * dy) / (segLen * segLen);
      if (tP * segLen < 0.25 || (1.0 - tP) * segLen < 0.25) return false;
      sx = Number((x1 + tP * dx).toFixed(3));
      sy = Number((y1 + tP * dy).toFixed(3));
    }

    const secNo = (state.beams || []).filter(b => b.is_secondary).length + 1;
    const newId = `DP-${state.storyIndex}-${secNo}-${Date.now() % 10000}`;
    const cloneBm = Object.assign({}, bm, {
      beam_id: newId,
      label: `${bm.label}b`,
      x1_m: sx, y1_m: sy, x2_m: x2, y2_m: y2,
      length_m: Number(Math.hypot(x2 - sx, y2 - sy).toFixed(2))
    });
    bm.x2_m = sx; bm.y2_m = sy;
    bm.length_m = Number(Math.hypot(sx - x1, sy - y1).toFixed(2));
    state.beams.push(cloneBm);
    state.selectedId = newId;
    return true;
  }

  function handleProToolClick(state, wPt, targetEl, snapWorld, helpers) {
    if (state.tool === "match") {
      let hitId = null;
      if (state.mode === "columns") {
        const g = targetEl.closest && targetEl.closest(".col-node");
        if (g) hitId = g.getAttribute("data-id");
      } else if (state.mode === "beams") {
        const g = targetEl.closest && targetEl.closest(".beam-node");
        if (g) hitId = g.getAttribute("data-id");
      } else if (state.mode === "slabs") {
        const g = targetEl.closest && targetEl.closest(".slab-node");
        if (g) hitId = g.getAttribute("data-id");
      }
      if (!hitId) return true;
      if (!state.matchSourceId) {
        state.matchSourceId = hitId;
        state.selectedId = hitId;
        if (state.mode === "slabs") state.selectedKind = "panel";
        helpers.renderAll();
      } else {
        applyMatchProperties(state, state.matchSourceId, hitId, helpers);
      }
      return true;
    }

    if (state.mode === "beams" && state.tool === "offset") {
      if (!state.offsetSrcId) {
        const bmG = targetEl.closest && targetEl.closest(".beam-node");
        if (bmG) {
          state.offsetSrcId = bmG.getAttribute("data-id");
          state.selectedId = state.offsetSrcId;
          state.offsetHover = wPt;
          helpers.renderAll();
        }
        return true;
      }
      const srcBm = (state.beams || []).find(b => b.beam_id === state.offsetSrcId && b.active);
      if (srcBm) {
        const off = computeOffsetBeamCoords(srcBm, state.offsetDistMm || 1500, wPt, state);
        if (off) {
          const secNo = state.beams.filter(b => b.is_secondary).length + 1;
          const newBid = state.isPlinth ? `DK-CAD-${secNo}-${Date.now() % 10000}` : `DP-${state.storyIndex}-${secNo}-${Date.now() % 10000}`;
          const recH = Math.max(250, Math.ceil((off.lenM * 1000.0 / 14.0) / 50.0) * 50);
          helpers.pushUndo();
          state.beams.push({
            beam_id: newBid,
            label: state.isPlinth ? `DKP${secNo}` : `DP${secNo}`,
            beam_type: state.isPlinth ? "Đà kiềng" : "Dầm phụ",
            position_role: "Dầm giữa",
            is_secondary: true,
            active: true,
            x1_m: off.x1_m, y1_m: off.y1_m, x2_m: off.x2_m, y2_m: off.y2_m,
            b_mm: srcBm.b_mm, h_mm: srcBm.h_mm,
            rec_b_mm: state.defaultSecB, rec_h_mm: Math.max(state.defaultSecH, recH),
            length_m: off.lenM
          });
          state.selectedId = newBid;
          state.dirty = true;
        }
      }
      state.offsetSrcId = null;
      state.offsetHover = null;
      helpers.renderAll();
      return true;
    }

    if (state.mode === "beams" && state.tool === "trim_ext") {
      const bmG = targetEl.closest && targetEl.closest(".beam-node");
      if (bmG) {
        const bm = (state.beams || []).find(b => b.beam_id === bmG.getAttribute("data-id") && b.active);
        if (bm && bm.is_secondary) {
          helpers.pushUndo();
          if (trimOrExtendBeam(bm, wPt, state)) {
            state.selectedId = bm.beam_id;
            state.dirty = true;
            helpers.renderAll();
          } else {
            state.undoStack.pop();
          }
        }
      }
      return true;
    }

    if (state.mode === "beams" && state.tool === "split") {
      const bmG = targetEl.closest && targetEl.closest(".beam-node");
      if (bmG) {
        const bm = (state.beams || []).find(b => b.beam_id === bmG.getAttribute("data-id") && b.active);
        if (bm && bm.is_secondary) {
          const sn = snapWorld(wPt.xM, wPt.yM, bm.beam_id);
          helpers.pushUndo();
          if (splitBeamAtClick(bm, sn, state)) {
            state.dirty = true;
            helpers.renderAll();
          } else {
            state.undoStack.pop();
          }
        }
      }
      return true;
    }
    return false;
  }

  function renderProOverlaySVG(state, worldToSvg) {
    let out = [];
    const pillBg = state.dark ? "rgba(8,15,28,0.92)" : "rgba(255,255,255,0.95)";

    // 1. Khung quét chọn Window (xanh dương) / Crossing (xanh lá nét đứt)
    if (state.marquee && state.marquee.moved && state.marquee.w0 && state.marquee.w1) {
      const p0 = worldToSvg(state.marquee.w0.xM, state.marquee.w0.yM);
      const p1 = worldToSvg(state.marquee.w1.xM, state.marquee.w1.yM);
      const rx = Math.min(p0.x, p1.x), ry = Math.min(p0.y, p1.y);
      const rw = Math.abs(p1.x - p0.x), rh = Math.abs(p1.y - p0.y);
      const isCross = (state.marquee.curX < state.marquee.startX);
      const col = isCross ? "#22c55e" : "#38bdf8";
      const fill = isCross ? "rgba(34,197,94,0.16)" : "rgba(56,189,248,0.16)";
      out.push(`<rect class="cad-marquee-box" x="${rx}" y="${ry}" width="${rw}" height="${rh}" fill="${fill}" stroke="${col}" stroke-width="1.5" ${isCross ? 'stroke-dasharray="6 3"' : ''} pointer-events="none"/>`);
    }

    // 2. Xem trước lệnh Offset dầm
    if (state.mode === "beams" && state.tool === "offset" && state.offsetSrcId && state.offsetHover) {
      const srcBm = (state.beams || []).find(b => b.beam_id === state.offsetSrcId && b.active);
      if (srcBm) {
        const off = computeOffsetBeamCoords(srcBm, state.offsetDistMm || 1500, state.offsetHover, state);
        if (off) {
          const p1 = worldToSvg(off.x1_m, off.y1_m), p2 = worldToSvg(off.x2_m, off.y2_m);
          const mx = 0.5 * (p1.x + p2.x), my = 0.5 * (p1.y + p2.y);
          out.push(`<g class="cad-offset-preview" pointer-events="none">
            <line x1="${p1.x}" y1="${p1.y}" x2="${p2.x}" y2="${p2.y}" stroke="#22c55e" stroke-width="4" stroke-opacity="0.72" stroke-dasharray="7 3"/>
            <rect x="${mx - 42}" y="${my - 15}" width="84" height="14" rx="3" fill="${pillBg}" stroke="#22c55e" stroke-width="0.9"/>
            <text x="${mx}" y="${my - 5}" text-anchor="middle" fill="#4ade80" font-size="8.4" font-weight="800">OFFSET ${Math.round(state.offsetDistMm || 1500)}mm</text>
          </g>`);
        }
      }
    }

    // 3. Nhãn nổi Dynamic Input ngay trên bản vẽ khi đang gõ số kích thước
    if (state.dynInput && isDynamicInputActive(state)) {
      let anchor = state.beamDrawHover || state.xformHover || state.slabPolyHover;
      if (anchor) {
        const pa = worldToSvg(anchor.xM, anchor.yM);
        const txt = `⌨️ ${state.dynInput} mm [Enter]`;
        const tw = Math.max(82, txt.length * 5.2 + 12);
        out.push(`<g class="cad-dyn-badge" pointer-events="none">
          <rect x="${pa.x + 12}" y="${pa.y + 8}" width="${tw}" height="17" rx="4" fill="${pillBg}" stroke="#facc15" stroke-width="1.2"/>
          <text x="${pa.x + 12 + tw * 0.5}" y="${pa.y + 19.5}" text-anchor="middle" fill="#facc15" font-size="8.8" font-weight="800">${txt}</text>
        </g>`);
      }
    }

    return out.join("");
  }

  function renderBatchInspector(inspector, state, helpers) {
    const ids = Array.isArray(state.multiSelectedIds) ? state.multiSelectedIds : [];
    if (ids.length < 2) return false;
    const dis = (state.locked || state.notDrawn) ? "disabled" : "";
    const idSet = new Set(ids);

    if (state.mode === "columns") {
      const items = (state.columns || []).filter(c => c.active && idSet.has(c.id));
      if (items.length < 2) return false;
      const bOpts = (helpers.DIM_OPTS || [200, 250, 300, 350, 400]).map(v => `<option value="${v}" ${v === items[0].b_mm ? "selected" : ""}>${v} mm</option>`).join("");
      const hOpts = (helpers.DIM_OPTS || [200, 250, 300, 350, 400]).map(v => `<option value="${v}" ${v === items[0].h_mm ? "selected" : ""}>${v} mm</option>`).join("");
      inspector.innerHTML = `
        <div class="ins-title">🟦 Đang chọn ${items.length} Cột (Sửa hàng loạt)</div>
        <div class="ins-ok">📋 Danh sách: <b>${items.map(c => c.id).slice(0, 8).join(", ")}${items.length > 8 ? "..." : ""}</b></div>
        <div class="ins-row">
          <label class="ins-field">Bề rộng b (mm)<select id="batColB" ${dis}>${bOpts}</select></label>
          <label class="ins-field">Chiều cao h (mm)<select id="batColH" ${dis}>${hOpts}</select></label>
        </div>
        <button class="btn active" id="btnBatApplyCol" ${dis}>⚡ Áp dụng b×h cho ${items.length} cột</button>
        <button class="btn" id="btnBatRotCol" ${dis}>↻ Xoay 90° tất cả ${items.length} cột</button>
        <button class="btn danger" id="btnBatDel" ${dis}>🗑️ Xóa ${items.length} cột đã chọn (Delete)</button>
        <button class="btn" id="btnBatClear">✖ Bỏ chọn nhiều</button>
      `;
      if (!state.locked && !state.notDrawn) {
        document.getElementById("btnBatApplyCol").onclick = () => {
          const nb = Number(document.getElementById("batColB").value);
          const nh = Number(document.getElementById("batColH").value);
          helpers.pushUndo();
          items.forEach(c => { c.b_mm = nb; c.h_mm = nh; });
          state.dirty = true; helpers.renderAll();
        };
        document.getElementById("btnBatRotCol").onclick = () => {
          helpers.pushUndo();
          items.forEach(c => { c.orientation_deg = (c.orientation_deg === 90) ? 0 : 90; });
          state.dirty = true; helpers.renderAll();
        };
        document.getElementById("btnBatDel").onclick = () => deleteMultiSelected(state, helpers);
      }
      document.getElementById("btnBatClear").onclick = () => { state.multiSelectedIds = []; helpers.renderAll(); };
      return true;
    }

    if (state.mode === "beams") {
      const items = (state.beams || []).filter(b => b.active && idSet.has(b.beam_id));
      if (items.length < 2) return false;
      const bOpts = (helpers.DIM_OPTS || [150, 200, 250, 300]).map(v => `<option value="${v}" ${v === items[0].b_mm ? "selected" : ""}>${v} mm</option>`).join("");
      const hOpts = (helpers.DIM_OPTS || [250, 300, 350, 400, 500]).map(v => `<option value="${v}" ${v === items[0].h_mm ? "selected" : ""}>${v} mm</option>`).join("");
      const btOpts = (helpers.BEAM_TYPE_OPTS || ["Dầm chính", "Dầm dọc", "Dầm phụ"]).map(t => `<option value="${t}" ${t === items[0].beam_type ? "selected" : ""}>${t}</option>`).join("");
      const posOpts = (helpers.BEAM_POS_OPTS || ["Dầm biên", "Dầm giữa"]).map(p => `<option value="${p}" ${p === items[0].position_role ? "selected" : ""}>${p}</option>`).join("");
      const relOpts = (helpers.BEAM_RELEASE_OPTS || [{ val: "semi_fixed", label: "Bán ngàm mặc định" }]).map(r => `<option value="${r.val}" ${r.val === (items[0].end_release || "semi_fixed") ? "selected" : ""}>${r.label}</option>`).join("");
      inspector.innerHTML = `
        <div class="ins-title">➖ Đang chọn ${items.length} Dầm (Sửa hàng loạt)</div>
        <div class="ins-ok">📋 Danh sách: <b>${items.map(b => b.label).slice(0, 8).join(", ")}${items.length > 8 ? "..." : ""}</b></div>
        <div class="ins-row">
          <label class="ins-field">Bề rộng b (mm)<select id="batBmB" ${dis}>${bOpts}</select></label>
          <label class="ins-field">Chiều cao h (mm)<select id="batBmH" ${dis}>${hOpts}</select></label>
        </div>
        <div class="ins-row">
          <label class="ins-field">Loại kết cấu<select id="batBmType" ${dis}>${btOpts}</select></label>
          <label class="ins-field">Vị trí biên/giữa<select id="batBmPos" ${dis}>${posOpts}</select></label>
        </div>
        <label class="ins-field">Vai trò cầu thang (DT / CT)<select id="batBmStairRole" ${dis}><option value="__keep__">— Giữ nguyên từng dầm —</option><option value="">Dầm thường</option><option value="DT">🪜 Dầm chiếu tới (DT)</option><option value="CT">🪜 Dầm chân thang (CT)</option></select></label>
        <label class="ins-field">Liên kết 2 đầu (End Release)<select id="batBmRel" ${dis}>${relOpts}</select></label>
        <button class="btn active" id="btnBatApplyBm" ${dis}>⚡ Áp dụng đồng loạt ${items.length} dầm</button>
        <button class="btn danger" id="btnBatDel" ${dis}>🗑️ Xóa ${items.length} dầm đã chọn (Delete)</button>
        <button class="btn" id="btnBatClear">✖ Bỏ chọn nhiều</button>
      `;
      if (!state.locked && !state.notDrawn) {
        document.getElementById("btnBatApplyBm").onclick = () => {
          const nb = Number(document.getElementById("batBmB").value);
          const nh = Number(document.getElementById("batBmH").value);
          const nt = document.getElementById("batBmType").value;
          const np = document.getElementById("batBmPos").value;
          const nr = document.getElementById("batBmRel").value;
          const nsr = (document.getElementById("batBmStairRole") || {}).value;
          helpers.pushUndo();
          items.forEach(b => { b.b_mm = nb; b.h_mm = nh; b.beam_type = nt; b.position_role = np; b.end_release = nr; if (nsr !== "__keep__" && nsr !== undefined) b.stair_beam_role = nsr; });
          state.dirty = true; helpers.renderAll();
        };
        document.getElementById("btnBatDel").onclick = () => deleteMultiSelected(state, helpers);
      }
      document.getElementById("btnBatClear").onclick = () => { state.multiSelectedIds = []; helpers.renderAll(); };
      return true;
    }

    if (state.mode === "slabs") {
      const items = (state.panels || []).filter(p => p.active && idSet.has(p.id));
      if (items.length < 2) return false;
      const hList = [80, 90, 100, 110, 120, 130, 140, 150, 160, 180, 200, 220, 250];
      const hOpts = hList.map(v => `<option value="${v}" ${v === items[0].h_mm ? "selected" : ""}>${v} mm</option>`).join("");
      const fnOpts = (state.roomFunctionLabels || ["Phòng ngủ"]).map(f => `<option value="${f}" ${f === items[0].func_label ? "selected" : ""}>${f}</option>`).join("");
      inspector.innerHTML = `
        <div class="ins-title">🟦 Đang chọn ${items.length} Ô Sàn (Sửa hàng loạt)</div>
        <div class="ins-ok">📋 Danh sách: <b>${items.map(p => p.panel_tag).slice(0, 8).join(", ")}${items.length > 8 ? "..." : ""}</b></div>
        <label class="ins-field">Bề dày h (mm)<select id="batSlH" ${dis}>${hOpts}</select></label>
        <label class="ins-field">Công năng phòng<select id="batSlFn" ${dis}>${fnOpts}</select></label>
        <button class="btn active" id="btnBatApplySl" ${dis}>⚡ Áp dụng cho ${items.length} ô sàn</button>
        <button class="btn danger" id="btnBatDel" ${dis}>🗑️ Xóa ${items.length} ô sàn (→ Trống)</button>
        <button class="btn" id="btnBatClear">✖ Bỏ chọn nhiều</button>
      `;
      if (!state.locked && !state.notDrawn) {
        document.getElementById("btnBatApplySl").onclick = () => {
          const nh = Number(document.getElementById("batSlH").value);
          const nf = document.getElementById("batSlFn").value;
          helpers.pushUndo();
          items.forEach(p => { p.h_mm = nh; p.func_label = nf; });
          state.dirty = true; helpers.renderAll();
        };
        document.getElementById("btnBatDel").onclick = () => deleteMultiSelected(state, helpers);
      }
      document.getElementById("btnBatClear").onclick = () => { state.multiSelectedIds = []; helpers.renderAll(); };
      return true;
    }
    return false;
  }

  window.CadAutoCadPro = {
    parseDynamicInputVectorM,
    isDynamicInputActive,
    selectByMarquee,
    toggleMultiSelectId,
    deleteMultiSelected,
    applyMatchProperties,
    computeOffsetBeamCoords,
    trimOrExtendBeam,
    splitBeamAtClick,
    handleProToolClick,
    renderProOverlaySVG,
    renderBatchInspector
  };
})();
