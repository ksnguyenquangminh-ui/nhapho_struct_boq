(function() {
  "use strict";

  function renderSupportFrameSVG(state, worldToSvg, dark) {
    let out = [];
    const PX_M = state.PX_M || 64.0;
    const bmFill = dark ? "rgba(100,116,139,0.22)" : "rgba(100,116,139,0.18)";
    const bmStroke = dark ? "rgba(148,163,184,0.55)" : "rgba(71,85,105,0.52)";
    const showRefBeams = (state.showGhost !== false) && (!window.StructUnifiedScene || window.StructUnifiedScene.isLayerVisible(state, "beams"));
    const showRefCols = !window.StructUnifiedScene || window.StructUnifiedScene.isLayerVisible(state, "columns");
    if (showRefBeams) {
      if (window.StructUnifiedScene && window.StructUnifiedScene.drawRefBeamsSVG) {
        out.push(window.StructUnifiedScene.drawRefBeamsSVG(state.supportBeams || [], worldToSvg, PX_M, dark, true));
      } else {
        (state.supportBeams || []).forEach(bm => {
          const p1 = worldToSvg(bm.x1_m, bm.y1_m), p2 = worldToSvg(bm.x2_m, bm.y2_m);
          const lenPx = Math.hypot(p2.x - p1.x, p2.y - p1.y);
          if (lenPx < 2) return;
          const wPx = Math.max(4, (Number(bm.b_mm || 200) / 1000.0) * PX_M);
          const mx = 0.5 * (p1.x + p2.x), my = 0.5 * (p1.y + p2.y);
          const ang = Math.atan2(p2.y - p1.y, p2.x - p1.x) * (180.0 / Math.PI);
          out.push(`<g transform="translate(${mx},${my}) rotate(${ang})" pointer-events="none">
            <rect x="${-lenPx * 0.5}" y="${-wPx * 0.5}" width="${lenPx}" height="${wPx}" fill="${bmFill}" stroke="${bmStroke}" stroke-width="1.0" stroke-dasharray="5 3"/>
          </g>`);
        });
      }
    }
    if (!showRefCols) return out.join("");
    if (window.StructUnifiedScene && window.StructUnifiedScene.drawRefColumnsSVG) {
      out.push(window.StructUnifiedScene.drawRefColumnsSVG(state.supportColumns || [], worldToSvg, dark));
    } else {
      (state.supportColumns || []).forEach(c => {
        const a = worldToSvg(c.x0_m, c.y0_m), b = worldToSvg(c.x1_m, c.y1_m);
        const rx = Math.min(a.x, b.x), ry = Math.min(a.y, b.y);
        const rw = Math.max(6, Math.abs(b.x - a.x)), rh = Math.max(6, Math.abs(b.y - a.y));
        out.push(`<rect x="${rx}" y="${ry}" width="${rw}" height="${rh}" fill="${dark ? 'rgba(203,213,225,0.52)' : 'rgba(51,65,85,0.48)'}" stroke="${dark ? '#e2e8f0' : '#0f172a'}" stroke-width="1.2" pointer-events="none"/>`);
      });
    }
    return out.join("");
  }

  function calcWallLoadJS(state, hM, thMm, brickType, openingRatio) {
    const h = Number(hM || 0), th = Number(thMm || 0);
    if (h <= 0 || th <= 0) return { gk: 0, gd: 0 };
    const phys = (state.wallPhysics || {})[brickType] || { gamma_kN_m3: 18.0, gamma_f: 1.1, plaster_mm: 30.0 };
    const red = Math.max(0, Math.min(1, 1.0 - Number(openingRatio || 0)));
    const bGk = (th / 1000.0) * phys.gamma_kN_m3 * h * red;
    const pGk = (phys.plaster_mm / 1000.0) * 18.0 * h * red;
    const bGd = bGk * phys.gamma_f;
    const pGd = pGk * 1.3;
    return { gk: Number((bGk + pGk).toFixed(2)), gd: Number((bGd + pGd).toFixed(2)) };
  }

  function getSelectedWallPreset(state) {
    const list = state.wallPresets || [];
    return list.find(p => p.key === state.wallPresetKey) || list[0] || {
      key: "gach_ong_200", label: "Tường 200 — Gạch ống", thickness_mm: 200,
      brick_type: "tuong_gach_ong_xay_vua", color: "#f97316", default_opening: 0.0
    };
  }

  function wallColorBySpec(th, brickType, dark) {
    if (th <= 0) return dark ? "#475569" : "#94a3b8";
    if (brickType === "vach_thach_cao_khung_xuong" || brickType === "vach_thach_cao_kinh") return "#e879f9";
    if (brickType === "vach_tam_cemboard_panel") return "#a78bfa";
    if (brickType === "vach_kinh_cuong_luc") return "#38bdf8";
    if (brickType === "tuong_gach_nhe_aac") return th >= 200 ? "#10b981" : "#34d399";
    if (brickType === "tuong_gach_dac") return th >= 200 ? "#ef4444" : "#fb7185";
    if (brickType === "tuong_gach_block_bt") return th >= 200 ? "#f59e0b" : "#fbbf24";
    return th >= 200 ? "#f97316" : "#22d3ee";
  }

  function wallShortTag(th, brickType, opRatio) {
    if (th <= 0) return "0mm";
    let pfx = `T${th}`;
    if (brickType === "vach_thach_cao_khung_xuong" || brickType === "vach_thach_cao_kinh") pfx = `TC${th}`;
    else if (brickType === "vach_tam_cemboard_panel") pfx = `CB${th}`;
    else if (brickType === "vach_kinh_cuong_luc") pfx = `Kính`;
    else if (brickType === "tuong_gach_nhe_aac") pfx = `AAC${th}`;
    else if (brickType === "tuong_gach_block_bt") pfx = `BLK${th}`;
    return pfx + (opRatio > 0 ? ` (${Math.round(opRatio * 100)}%)` : "");
  }

  function computeRevitWallCenterline(pStart, pEnd, thMm, alignMode) {
    const dx = pEnd.xM - pStart.xM, dy = pEnd.yM - pStart.yM;
    const L = Math.hypot(dx, dy);
    if (L < 1e-4) return { x1: pStart.xM, y1: pStart.yM, x2: pEnd.xM, y2: pEnd.yM, lenM: 0 };
    const nx = -dy / L, ny = dx / L;
    const halfTh = (Number(thMm || 100) / 1000.0) * 0.5;
    let off = 0.0;
    if (alignMode === "edge_left") off = -halfTh;
    else if (alignMode === "edge_right") off = +halfTh;
    return {
      x1: Number((pStart.xM + nx * off).toFixed(3)),
      y1: Number((pStart.yM + ny * off).toFixed(3)),
      x2: Number((pEnd.xM + nx * off).toFixed(3)),
      y2: Number((pEnd.yM + ny * off).toFixed(3)),
      lenM: Number(L.toFixed(2))
    };
  }

  function deleteSelectedWall(state, helpers) {
    if (state.locked || !state.selectedId) return false;
    if (state.selectedKind === "wall") {
      const w = (state.walls || []).find(it => it.segment_id === state.selectedId);
      if (w && Number(w.thickness_mm || 0) > 0) {
        helpers.pushUndo();
        w.thickness_mm = 0; w.gk_kN_m = 0; w.gd_kN_m = 0;
        state.dirty = true; helpers.renderAll();
        return true;
      }
    } else if (state.selectedKind === "pwall") {
      const before = (state.partitionWalls || []).length;
      if (before > 0) {
        helpers.pushUndo();
        state.partitionWalls = state.partitionWalls.filter(x => x.wall_id !== state.selectedId);
        state.selectedId = null; state.selectedKind = null; state.dirty = true; helpers.renderAll();
        return true;
      }
    }
    return false;
  }

  function renderWallsSVG(svg, state, worldToSvg) {
    const dark = state.dark;
    const PX_M = state.PX_M || 64.0;
    const pillBg = dark ? "rgba(8,15,28,0.90)" : "rgba(255,255,255,0.94)";
    let parts = [];
    parts.push(`<g transform="translate(${state.tx},${state.ty}) scale(${state.scale})">`);
    if (window.CadOsnapTools) parts.push(window.CadOsnapTools.renderGridAnd3LayerDimsSVG(state, worldToSvg));
    parts.push(renderSupportFrameSVG(state, worldToSvg, dark));

    let cnt200 = 0, cnt100 = 0, totLen = 0;
    (state.walls || []).forEach(w => {
      const th = Number(w.thickness_mm || 0);
      const effH = (w.height_mode === "custom" && Number(w.custom_height_m || 0) > 0.05) ? Number(w.custom_height_m) : Number(w.auto_height_m || w.eff_height_m || 3.0);
      w.eff_height_m = Number(effH.toFixed(2));
      const ld = w.beam_active ? calcWallLoadJS(state, effH, th, w.brick_type, w.opening_ratio) : { gk: 0, gd: 0 };
      w.gk_kN_m = ld.gk; w.gd_kN_m = ld.gd;

      let wx1 = w.x1_m, wy1 = w.y1_m, wx2 = w.x2_m, wy2 = w.y2_m;
      if (th > 0 && (w.align_mode === "edge_left" || w.align_mode === "edge_right")) {
        const dx = wx2 - wx1, dy = wy2 - wy1, L = Math.hypot(dx, dy);
        if (L > 1e-4) {
          const bMm = Number(w.beam_b_mm || 200);
          const shiftM = Math.max(0.02, Math.abs(bMm - th) * 0.5 / 1000.0);
          const sgn = (w.align_mode === "edge_left") ? -1.0 : 1.0;
          wx1 += (-dy / L) * shiftM * sgn; wy1 += (dx / L) * shiftM * sgn;
          wx2 += (-dy / L) * shiftM * sgn; wy2 += (dx / L) * shiftM * sgn;
        }
      }
      const p1 = worldToSvg(wx1, wy1), p2 = worldToSvg(wx2, wy2);
      const lenPx = Math.hypot(p2.x - p1.x, p2.y - p1.y);
      if (lenPx < 2) return;
      if (th >= 200) cnt200 += 1;
      else if (th > 0) cnt100 += 1;
      if (th > 0) totLen += Number(w.length_m || 0);

      const isSel = (state.selectedKind === "wall" && state.selectedId === w.segment_id) || (state.tool === "match" && state.matchSourceId === w.segment_id);
      const wPx = th > 0 ? Math.max(4.5, (th / 1000.0) * PX_M * 1.15) : 4.0;
      const mx = 0.5 * (p1.x + p2.x), my = 0.5 * (p1.y + p2.y);
      let ang = Math.atan2(p2.y - p1.y, p2.x - p1.x) * (180.0 / Math.PI);
      const col = wallColorBySpec(th, w.brick_type, dark);
      const fillOp = th > 0 ? (w.beam_active ? 0.65 : 0.35) : 0.08;
      const dash = th === 0 ? ' stroke-dasharray="5 4"' : (!w.beam_active ? ' stroke-dasharray="3 2"' : "");
      let lblAng = ang;
      if (lblAng > 90) lblAng -= 180;
      if (lblAng < -90) lblAng += 180;
      const lbl = wallShortTag(th, w.brick_type, w.opening_ratio);

      parts.push(`<g class="wall-node" data-id="${w.segment_id}" style="cursor:${state.tool === 'erase' ? 'crosshair' : 'pointer'};">
        <g transform="translate(${mx},${my}) rotate(${ang})">
          <rect x="${-lenPx * 0.5}" y="${-wPx * 0.5}" width="${lenPx}" height="${wPx}" fill="${col}" fill-opacity="${fillOp}" stroke="${isSel ? '#facc15' : col}" stroke-width="${isSel ? 2.4 : 1.2}"${dash}/>
          <rect x="${-lenPx * 0.5}" y="-11" width="${lenPx}" height="22" fill="transparent"/>
        </g>
        ${(th > 0 || isSel) && lenPx > 36 ? `<g transform="translate(${mx},${my}) rotate(${lblAng})" pointer-events="none">
          <rect x="-32" y="-8" width="64" height="14" rx="3" fill="${pillBg}" stroke="${isSel ? '#facc15' : col}" stroke-width="0.8"/>
          <text x="0" y="2" text-anchor="middle" fill="${isSel ? '#facc15' : col}" font-size="7.8" font-weight="800">${lbl}</text>
        </g>` : ""}
      </g>`);
    });

    (state.partitionWalls || []).forEach(pw => {
      const effHp = (pw.height_mode === "auto") ? Number(pw.auto_height_m || state.defaultPartH || 3.0) : Number(pw.height_m || 2.8);
      pw.height_m = Number(effHp.toFixed(2));
      const ldp = calcWallLoadJS(state, effHp, pw.thickness_mm, pw.brick_type, pw.opening_ratio);
      pw.gk_kN_m = ldp.gk; pw.gd_kN_m = ldp.gd;
      totLen += Number(pw.length_m || 0);

      const p1 = worldToSvg(pw.x1_m, pw.y1_m), p2 = worldToSvg(pw.x2_m, pw.y2_m);
      const lenPx = Math.hypot(p2.x - p1.x, p2.y - p1.y);
      if (lenPx < 2) return;
      const isSel = (state.selectedKind === "pwall" && state.selectedId === pw.wall_id);
      const mx = 0.5 * (p1.x + p2.x), my = 0.5 * (p1.y + p2.y);
      const ang = Math.atan2(p2.y - p1.y, p2.x - p1.x) * (180.0 / Math.PI);
      const wPx = Math.max(4.5, (Number(pw.thickness_mm || 100) / 1000.0) * PX_M * 1.15);
      const pCol = wallColorBySpec(Number(pw.thickness_mm || 100), pw.brick_type, dark);
      parts.push(`<g class="pwall-node" data-id="${pw.wall_id}" style="cursor:${state.tool === 'erase' ? 'crosshair' : 'pointer'};">
        <g transform="translate(${mx},${my}) rotate(${ang})">
          <rect x="${-lenPx * 0.5}" y="${-wPx * 0.5}" width="${lenPx}" height="${wPx}" fill="${pCol}" fill-opacity="0.68" stroke="${isSel ? '#facc15' : '#f8fafc'}" stroke-width="${isSel ? 2.4 : 1.2}"/>
          <rect x="${-lenPx * 0.5}" y="-10" width="${lenPx}" height="20" fill="transparent"/>
        </g>
        <text x="${mx}" y="${my - 6}" text-anchor="middle" fill="${pCol}" font-size="8.0" font-weight="800" pointer-events="none">${pw.name} (${wallShortTag(pw.thickness_mm, pw.brick_type, 0)})</text>
      </g>`);
    });

    if (!state.locked && state.tool === "add" && state.wallDrawStart && state.wallDrawHover) {
      const preset = getSelectedWallPreset(state);
      const cl = computeRevitWallCenterline(state.wallDrawStart, state.wallDrawHover, preset.thickness_mm, state.wallAlignMode);
      const loc1 = worldToSvg(state.wallDrawStart.xM, state.wallDrawStart.yM);
      const loc2 = worldToSvg(state.wallDrawHover.xM, state.wallDrawHover.yM);
      const c1 = worldToSvg(cl.x1, cl.y1), c2 = worldToSvg(cl.x2, cl.y2);
      const lenPx = Math.hypot(c2.x - c1.x, c2.y - c1.y);
      const mx = 0.5 * (c1.x + c2.x), my = 0.5 * (c1.y + c2.y);
      const ang = Math.atan2(c2.y - c1.y, c2.x - c1.x) * (180.0 / Math.PI);
      const wPx = Math.max(5.0, (preset.thickness_mm / 1000.0) * PX_M * 1.15);
      const dMm = Math.round(cl.lenM * 1000);
      const alTag = state.wallAlignMode === "edge_left" ? "Biên trái" : (state.wallAlignMode === "edge_right" ? "Biên phải" : "Tim");
      parts.push(`<g pointer-events="none">
        <g transform="translate(${mx},${my}) rotate(${ang})">
          <rect x="${-lenPx * 0.5}" y="${-wPx * 0.5}" width="${lenPx}" height="${wPx}" fill="${preset.color || '#f97316'}" fill-opacity="0.48" stroke="${preset.color || '#f97316'}" stroke-width="1.5"/>
        </g>
        <line x1="${loc1.x}" y1="${loc1.y}" x2="${loc2.x}" y2="${loc2.y}" stroke="#facc15" stroke-width="1.8" stroke-dasharray="5 3"/>
        <text x="${mx}" y="${my - 10}" text-anchor="middle" fill="#facc15" font-size="9" font-weight="800">L=${dMm}mm • ${wallShortTag(preset.thickness_mm, preset.brick_type, 0)} • ${alTag} (Space đổi bên)</text>
      </g>`);
    }

    if (window.CadOsnapTools) {
      parts.push(window.CadOsnapTools.renderAnalyticalOverlaySVG(state, worldToSvg));
      parts.push(window.CadOsnapTools.renderUserDimsSVG(state, worldToSvg));
      parts.push(window.CadOsnapTools.renderOsnapMarkerSVG(state.activeSnap, worldToSvg, dark));
    }
    parts.push(`</g>`);
    svg.innerHTML = parts.join("");
    return { cnt200, cnt100, totLen, partCount: (state.partitionWalls || []).length };
  }

  function renderStairsSVG(svg, state, worldToSvg) {
    const dark = state.dark;
    const pillBg = dark ? "rgba(8,15,28,0.92)" : "rgba(255,255,255,0.94)";
    let parts = [];
    parts.push(`<g transform="translate(${state.tx},${state.ty}) scale(${state.scale})">`);
    if (window.CadOsnapTools) parts.push(window.CadOsnapTools.renderGridAnd3LayerDimsSVG(state, worldToSvg));

    // Các ô lưới click chọn nhanh vị trí đặt cầu thang / thang máy
    (state.bays || []).forEach(b => {
      const a = worldToSvg(b.x0_m, b.y0_m), c = worldToSvg(b.x1_m, b.y1_m);
      const rx = Math.min(a.x, c.x), ry = Math.min(a.y, c.y);
      const rw = Math.abs(c.x - a.x), rh = Math.abs(c.y - a.y);
      const isSwBay = state.stair && state.stair.enabled && state.stair.bay_ix === b.bay_ix && state.stair.bay_iy === b.bay_iy;
      parts.push(`<g class="stair-bay-node" data-ix="${b.bay_ix}" data-iy="${b.bay_iy}" style="cursor:pointer;">
        <rect x="${rx + 2}" y="${ry + 2}" width="${Math.max(4, rw - 4)}" height="${Math.max(4, rh - 4)}" fill="${isSwBay ? 'rgba(250,204,21,0.10)' : 'rgba(56,189,248,0.05)'}" stroke="${isSwBay ? '#facc15' : 'rgba(148,163,184,0.22)'}" stroke-width="${isSwBay ? 1.5 : 0.8}"/>
        <text x="${rx + rw * 0.5}" y="${ry + rh * 0.5}" text-anchor="middle" fill="${dark ? 'rgba(148,163,184,0.45)' : 'rgba(71,85,105,0.45)'}" font-size="9" font-weight="600" pointer-events="none">${b.label}</text>
      </g>`);
    });

    parts.push(renderSupportFrameSVG(state, worldToSvg, dark));

    // Vẽ chi tiết ô Cầu thang bộ (bậc thang, chiếu nghỉ, DCN, mũi tên hướng lên)
    const sw = state.stair;
    if (sw && sw.enabled) {
      const bay = (state.bays || []).find(b => b.bay_ix === sw.bay_ix && b.bay_iy === sw.bay_iy);
      if (bay) {
        let sx0 = bay.x0_m, sy0 = bay.y0_m, sx1 = bay.x1_m, sy1 = bay.y1_m;
        if (!sw.full_bay) {
          const w = Math.min(Number(sw.width_m || 2.4), bay.x1_m - bay.x0_m);
          const l = Math.min(Number(sw.length_m || 4.0), bay.y1_m - bay.y0_m);
          if (sw.anchor === "Phải") { sx0 = bay.x1_m - w; sx1 = bay.x1_m; sy0 = bay.y0_m; sy1 = bay.y0_m + l; }
          else if (sw.anchor === "Trên") { sx0 = bay.x0_m; sx1 = bay.x0_m + w; sy0 = bay.y1_m - l; sy1 = bay.y1_m; }
          else { sx0 = bay.x0_m; sx1 = bay.x0_m + w; sy0 = bay.y0_m; sy1 = bay.y0_m + l; }
        }
        sw.rect = [sx0, sy0, sx1, sy1];
        const p0 = worldToSvg(sx0, sy0), p1 = worldToSvg(sx1, sy1);
        const rx = Math.min(p0.x, p1.x), ry = Math.min(p0.y, p1.y);
        const rw = Math.abs(p1.x - p0.x), rh = Math.abs(p1.y - p0.y);
        const isSel = (state.selectedKind === "stair");
        let treadLines = "";
        const horizSteps = (sw.span_direction === "Y") ? (!state.landscape) : state.landscape;
        const nDraw = Math.min(14, Math.max(6, Math.floor((sw.num_steps || 21) / 2)));
        if (horizSteps) {
          const pad = rh * 0.22;
          for (let i = 0; i <= nDraw; i++) {
            const yy = ry + pad + ((rh - 2 * pad) * i) / nDraw;
            treadLines += `<line x1="${rx + 3}" y1="${yy}" x2="${rx + rw - 3}" y2="${yy}" stroke="#fbbf24" stroke-opacity="0.55" stroke-width="1"/>`;
          }
          if (sw.stair_type_code !== "1_ve_thang") {
            treadLines += `<line x1="${rx + rw * 0.5}" y1="${ry + pad}" x2="${rx + rw * 0.5}" y2="${ry + rh - pad}" stroke="#f59e0b" stroke-width="1.6"/>`;
            treadLines += `<line x1="${rx + 2}" y1="${ry + pad}" x2="${rx + rw - 2}" y2="${ry + pad}" stroke="#38bdf8" stroke-width="2" stroke-dasharray="5 3"/>`;
          }
        } else {
          const pad = rw * 0.22;
          for (let i = 0; i <= nDraw; i++) {
            const xx = rx + pad + ((rw - 2 * pad) * i) / nDraw;
            treadLines += `<line x1="${xx}" y1="${ry + 3}" x2="${xx}" y2="${ry + rh - 3}" stroke="#fbbf24" stroke-opacity="0.55" stroke-width="1"/>`;
          }
          if (sw.stair_type_code !== "1_ve_thang") {
            treadLines += `<line x1="${rx + pad}" y1="${ry + rh * 0.5}" x2="${rx + rw - pad}" y2="${ry + rh * 0.5}" stroke="#f59e0b" stroke-width="1.6"/>`;
            treadLines += `<line x1="${rx + pad}" y1="${ry + 2}" x2="${rx + pad}" y2="${ry + rh - 2}" stroke="#38bdf8" stroke-width="2" stroke-dasharray="5 3"/>`;
          }
        }
        parts.push(`<g class="stair-obj-node" style="cursor:pointer;">
          <rect x="${rx}" y="${ry}" width="${rw}" height="${rh}" fill="rgba(245,158,11,0.22)" stroke="${isSel ? '#38bdf8' : '#f59e0b'}" stroke-width="${isSel ? 2.6 : 1.8}"/>
          ${treadLines}
          <rect x="${rx + rw * 0.5 - 54}" y="${ry + rh * 0.5 - 11}" width="108" height="22" rx="4" fill="${pillBg}" stroke="#f59e0b" stroke-width="1"/>
          <text x="${rx + rw * 0.5}" y="${ry + rh * 0.5 + 3}" text-anchor="middle" fill="#fbbf24" font-size="8.6" font-weight="800">THANG ${sw.num_steps}b (${sw.waist_mm}mm)</text>
        </g>`);
      }
    }

    // Vẽ giếng Thang máy (nếu bật)
    const ev = state.elevator;
    if (ev && ev.enabled) {
      let er = ev.rect;
      if (!er || er.length < 4) {
        const bay = (state.bays || []).find(b => b.bay_ix === ev.bay_ix && b.bay_iy === ev.bay_iy) || (state.bays || [])[0];
        if (bay) {
          const cx = (ev.inside_stair_u3 && sw && sw.enabled && sw.rect) ? 0.5 * (sw.rect[0] + sw.rect[2]) : 0.5 * (bay.x0_m + bay.x1_m);
          const cy = (ev.inside_stair_u3 && sw && sw.enabled && sw.rect) ? 0.5 * (sw.rect[1] + sw.rect[3]) : 0.5 * (bay.y0_m + bay.y1_m);
          er = [cx - 0.5 * ev.shaft_w_m, cy - 0.5 * ev.shaft_l_m, cx + 0.5 * ev.shaft_w_m, cy + 0.5 * ev.shaft_l_m];
          ev.rect = er;
        }
      }
      if (er && er.length >= 4) {
        const p0 = worldToSvg(er[0], er[1]), p1 = worldToSvg(er[2], er[3]);
        const rx = Math.min(p0.x, p1.x), ry = Math.min(p0.y, p1.y);
        const rw = Math.abs(p1.x - p0.x), rh = Math.abs(p1.y - p0.y);
        const isSel = (state.selectedKind === "elevator");
        parts.push(`<g class="elev-obj-node" style="cursor:pointer;">
          <rect x="${rx}" y="${ry}" width="${rw}" height="${rh}" fill="rgba(168,85,247,0.28)" stroke="${isSel ? '#38bdf8' : '#c084fc'}" stroke-width="${isSel ? 2.6 : 2.0}"/>
          <line x1="${rx}" y1="${ry}" x2="${rx + rw}" y2="${ry + rh}" stroke="#c084fc" stroke-opacity="0.7" stroke-width="1.2" stroke-dasharray="4 3"/>
          <line x1="${rx + rw}" y1="${ry}" x2="${rx}" y2="${ry + rh}" stroke="#c084fc" stroke-opacity="0.7" stroke-width="1.2" stroke-dasharray="4 3"/>
          <rect x="${rx + rw * 0.5 - 32}" y="${ry + rh * 0.5 - 9}" width="64" height="17" rx="3" fill="${pillBg}" stroke="#c084fc" stroke-width="0.9"/>
          <text x="${rx + rw * 0.5}" y="${ry + rh * 0.5 + 3}" text-anchor="middle" fill="#e9d5ff" font-size="8.4" font-weight="800">TM ${ev.capacity_kg}kg</text>
        </g>`);
      }
    }

    if (window.CadOsnapTools) {
      parts.push(window.CadOsnapTools.renderAnalyticalOverlaySVG(state, worldToSvg));
      parts.push(window.CadOsnapTools.renderUserDimsSVG(state, worldToSvg));
      parts.push(window.CadOsnapTools.renderOsnapMarkerSVG(state.activeSnap, worldToSvg, dark));
    }
    parts.push(`</g>`);
    svg.innerHTML = parts.join("");
    return { stairOn: Boolean(sw && sw.enabled), elevOn: Boolean(ev && ev.enabled) };
  }

  function renderSubstructureSVG(svg, state, worldToSvg) {
    const dark = state.dark;
    const PX_M = state.PX_M || 64.0;
    const pillBg = dark ? "rgba(8,15,28,0.92)" : "rgba(255,255,255,0.94)";
    let parts = [];
    parts.push(`<g transform="translate(${state.tx},${state.ty}) scale(${state.scale})">`);
    if (window.CadOsnapTools) parts.push(window.CadOsnapTools.renderGridAnd3LayerDimsSVG(state, worldToSvg));

    let activeFnd = 0, activeTie = 0;

    // 1. Lớp Móng băng (nếu có)
    if (state.showFnd !== false && Array.isArray(state.strips) && state.strips.length > 0) {
      state.strips.forEach(st => {
        if (!st.active) return;
        const w = Number(st.width_m || 1.2), ecc = Number(st.ecc_m || 0), coord = Number(st.coord_m || 0);
        const exS = Number(st.ext_start_m || 0.15), exE = Number(st.ext_end_m || 0.15);
        let x0, y0, x1, y1;
        if (String(st.axis_dir || "Y").toUpperCase() === "X") {
          x0 = -exS; x1 = state.widthM + exE; y0 = coord + ecc - 0.5 * w; y1 = coord + ecc + 0.5 * w;
        } else {
          y0 = -exS; y1 = state.lengthM + exE; x0 = coord + ecc - 0.5 * w; x1 = coord + ecc + 0.5 * w;
        }
        const a = worldToSvg(x0, y0), b = worldToSvg(x1, y1);
        parts.push(`<rect x="${Math.min(a.x, b.x)}" y="${Math.min(a.y, b.y)}" width="${Math.abs(b.x - a.x)}" height="${Math.abs(b.y - a.y)}" fill="rgba(56,189,248,0.20)" stroke="#38bdf8" stroke-width="1.6"/>`);
      });
    }

    // 2. Lớp Móng đơn / Đài cọc (click chọn chỉnh trực tiếp b×l, số cọc, H, lệch tâm e_x, e_y)
    if (state.showFnd !== false) {
      (state.foundations || []).forEach(f => {
        const cx = Number(f.x_m || 0) + Number(f.ecc_x_m || 0);
        const cy = Number(f.y_m || 0) + Number(f.ecc_y_m || 0);
        const bx = Number(f.bx_m || 1.2), by = Number(f.by_m || 1.4);
        const a = worldToSvg(cx - 0.5 * bx, cy - 0.5 * by), b = worldToSvg(cx + 0.5 * bx, cy + 0.5 * by);
        const rx = Math.min(a.x, b.x), ry = Math.min(a.y, b.y);
        const rw = Math.abs(b.x - a.x), rh = Math.abs(b.y - a.y);
        const isSel = (state.selectedKind === "fnd" && state.selectedId === f.uid);
        if (f.active !== false) activeFnd += 1;
        const fillCol = (f.active === false) ? "rgba(100,116,139,0.12)" : (f.type === "pile" ? "rgba(245,158,11,0.24)" : "rgba(56,189,248,0.24)");
        const strCol = isSel ? "#facc15" : (f.active === false ? "#64748b" : (f.type === "pile" ? "#f59e0b" : "#38bdf8"));
        let pilesSvg = "";
        if (f.active !== false && Array.isArray(f.pile_offsets_m)) {
          f.pile_offsets_m.forEach(po => {
            const pp = worldToSvg(cx + Number(po[0] || 0), cy + Number(po[1] || 0));
            pilesSvg += `<circle cx="${pp.x}" cy="${pp.y}" r="5.2" fill="rgba(251,146,60,0.45)" stroke="#fb923c" stroke-width="1.3"/>`;
          });
        }
        const lbl = f.type === "pile" ? `${f.name} (${f.n_piles}c)` : `${f.name} (${bx.toFixed(1)}×${by.toFixed(1)})`;
        parts.push(`<g class="fnd-node" data-id="${f.uid}" style="cursor:pointer;">
          <rect x="${rx}" y="${ry}" width="${rw}" height="${rh}" fill="${fillCol}" stroke="${strCol}" stroke-width="${isSel ? 2.6 : 1.5}" ${f.active === false ? 'stroke-dasharray="4 3"' : ""}/>
          ${pilesSvg}
          <rect x="${rx + rw * 0.5 - 38}" y="${ry + rh + 2}" width="76" height="14" rx="3" fill="${pillBg}" stroke="${strCol}" stroke-width="0.7" pointer-events="none"/>
          <text x="${rx + rw * 0.5}" y="${ry + rh + 12}" text-anchor="middle" fill="${strCol}" font-size="7.8" font-weight="800" pointer-events="none">${lbl}</text>
        </g>`);
      });
    }

    // 3. Lớp Đà kiềng (tham chiếu từ Tab 2)
    if (state.showDk && state.showGhost !== false) {
      (state.plinthBeams || []).forEach(pb => {
        const p1 = worldToSvg(pb.x1_m, pb.y1_m), p2 = worldToSvg(pb.x2_m, pb.y2_m);
        const lenPx = Math.hypot(p2.x - p1.x, p2.y - p1.y);
        if (lenPx < 2) return;
        const wPx = Math.max(4, (Number(pb.b_mm || 200) / 1000.0) * PX_M);
        const mx = 0.5 * (p1.x + p2.x), my = 0.5 * (p1.y + p2.y);
        const ang = Math.atan2(p2.y - p1.y, p2.x - p1.x) * (180.0 / Math.PI);
        parts.push(`<g transform="translate(${mx},${my}) rotate(${ang})" pointer-events="none">
          <rect x="${-lenPx * 0.5}" y="${-wPx * 0.5}" width="${lenPx}" height="${wPx}" fill="rgba(168,85,247,0.18)" stroke="#a855f7" stroke-width="1.0" stroke-dasharray="5 3"/>
        </g>`);
      });
    }

    // 4. Lớp Giằng móng (click chọn đổi b×h / bật-tắt)
    if (state.showTie !== false) {
      (state.tieBeams || []).forEach(tb => {
        const p1 = worldToSvg(tb.x1_m, tb.y1_m), p2 = worldToSvg(tb.x2_m, tb.y2_m);
        const lenPx = Math.hypot(p2.x - p1.x, p2.y - p1.y);
        if (lenPx < 2) return;
        if (tb.enabled) activeTie += 1;
        const isSel = (state.selectedKind === "tie" && state.selectedId === tb.pair_id);
        const wPx = Math.max(4.5, (Number(tb.b_mm || 200) / 1000.0) * PX_M);
        const mx = 0.5 * (p1.x + p2.x), my = 0.5 * (p1.y + p2.y);
        const ang = Math.atan2(p2.y - p1.y, p2.x - p1.x) * (180.0 / Math.PI);
        const col = tb.enabled ? "#10b981" : "#64748b";
        parts.push(`<g class="tie-node" data-id="${tb.pair_id}" style="cursor:pointer;">
          <g transform="translate(${mx},${my}) rotate(${ang})">
            <rect x="${-lenPx * 0.5}" y="${-wPx * 0.5}" width="${lenPx}" height="${wPx}" fill="${col}" fill-opacity="${tb.enabled ? 0.50 : 0.10}" stroke="${isSel ? '#facc15' : col}" stroke-width="${isSel ? 2.4 : 1.2}" ${tb.enabled ? "" : 'stroke-dasharray="4 3"'}/>
            <rect x="${-lenPx * 0.5}" y="-10" width="${lenPx}" height="20" fill="transparent"/>
          </g>
        </g>`);
      });
    }

    // 5. Cổ cột
    (state.supportColumns || []).forEach(c => {
      const a = worldToSvg(c.x0_m, c.y0_m), b = worldToSvg(c.x1_m, c.y1_m);
      parts.push(`<rect x="${Math.min(a.x, b.x)}" y="${Math.min(a.y, b.y)}" width="${Math.max(6, Math.abs(b.x - a.x))}" height="${Math.max(6, Math.abs(b.y - a.y))}" fill="#e2e8f0" stroke="#0f172a" stroke-width="1.3" pointer-events="none"/>`);
    });

    if (window.CadOsnapTools) {
      parts.push(window.CadOsnapTools.renderAnalyticalOverlaySVG(state, worldToSvg));
      parts.push(window.CadOsnapTools.renderUserDimsSVG(state, worldToSvg));
      parts.push(window.CadOsnapTools.renderOsnapMarkerSVG(state.activeSnap, worldToSvg, dark));
    }
    parts.push(`</g>`);
    svg.innerHTML = parts.join("");
    return { activeFnd, activeTie };
  }

  function renderAuxInspector(inspector, state, helpers) {
    const dis = state.locked ? "disabled" : "";
    const fmtCosA = z => (Math.abs(Number(z || 0)) < 1e-4 ? "±0.00m" : `${Number(z) > 0 ? "+" : ""}${Number(z).toFixed(2)}m`);
    const metaA = state.cadMeta || {};
    if (state.mode === "walls") {
      const presetOptsHtml = `<option value="">— Chọn nhanh mẫu tường —</option>` + (state.wallPresets || []).map(p => `<option value="${p.key}">${p.label}</option>`).join("");
      const alignOptsHtml = (cur) => [
        ["center", "⎯ Vẽ tim tường"],
        ["edge_left", "◧ Vẽ biên trái"],
        ["edge_right", "◨ Vẽ biên phải"]
      ].map(([k, l]) => `<option value="${k}" ${k === (cur || "center") ? "selected" : ""}>${l}</option>`).join("");

      if (state.selectedKind === "wall" && state.selectedId) {
        const w = (state.walls || []).find(it => it.segment_id === state.selectedId);
        if (w) {
          const thOpts = [0, 100, 110, 150, 200, 220, 250].map(v => `<option value="${v}" ${v === Number(w.thickness_mm) ? "selected" : ""}>${v === 0 ? "0 mm (Không xây)" : v + " mm"}</option>`).join("");
          const matOpts = (state.brickTypes || []).map(k => `<option value="${k}" ${k === w.brick_type ? "selected" : ""}>${(state.brickLabels || {})[k] || k}</option>`).join("");
          const isCustH = (w.height_mode === "custom");
          const totGd = Number(((w.gd_kN_m || 0) * (w.length_m || 0)).toFixed(1));
          const wZBot = Number(metaA.z_bot_m != null ? metaA.z_bot_m : 0.0);
          const wEffH = Number(w.eff_height_m || 0);
          const wZTop = Number((wZBot + wEffH).toFixed(2));
          const wBotLbl = String(metaA.bot_label || (state.isGround ? "Đà kiềng / Nền Tầng 1" : state.storyLabel));
          const wTopLbl = String(metaA.top_label || "Đáy dầm / sàn tầng trên");
          const wHasTh = Number(w.thickness_mm || 0) > 0;
          const wFemCls = !w.beam_active ? "ins-warn" : (wHasTh ? "ins-ok" : "ins-warn info");
          const wFemBadge = !w.beam_active ? "⚠️ Dầm đỡ đang TẮT" : (wHasTh ? "✅ Tải tường truyền dầm FEM" : "⬜ Không xây tường (0 mm)");
          const wFemLead = !w.beam_active
            ? "Đoạn dầm đỡ tường này đang tắt ở Tab 2 — bật lại dầm hoặc đưa chiều dày tường về 0 mm."
            : (wHasTh
                ? `Tải phân bố đều g_tc = ${w.gk_kN_m || 0} kN/m • g_tt = ${w.gd_kN_m || 0} kN/m (Σ = ${totGd} kN).`
                : "Đoạn dầm này hiện không mang tải trọng tường xây.");
          inspector.innerHTML = `
            <div class="ins-title">🧱 Tường ${state.isGround ? "Đà kiềng" : "trên dầm"} — ${w.span_name}</div>
            <div class="${wFemCls}">
              <b>${wFemBadge}:</b> ${wFemLead}
              <div style="margin-top:5px;padding-top:4px;border-top:1px dashed var(--border);font-size:10.2px;line-height:1.4;">
                <div style="font-weight:700;margin-bottom:2px;">⚙️ Mô hình nội lực 2D / 3D:</div>
                <div>• Đặt tải phân bố đều dọc thanh ${state.isGround ? "Đà kiềng" : "Dầm khung"} trong cả FEM 2D và FEM 3D (đã xét chiều dày vữa trát &amp; hệ số trừ cửa ${Math.round((w.opening_ratio || 0) * 100)}%).</div>
                <div>• Khối lượng tĩnh của tường được quy đổi vào khối lượng tầng khi tính tải trọng động đất &amp; kiểm tra chuyển vị ngang.</div>
              </div>
            </div>
            <div style="font-size:10.6px;padding:6px 8px;border:1px solid var(--border);border-radius:6px;background:rgba(56,189,248,0.06);line-height:1.45;">
              <div style="font-weight:700;color:var(--accent);margin-bottom:2px;">📏 Ràng buộc cao độ tường</div>
              <div>Chân tường: <b>${wBotLbl}</b> (<b>${fmtCosA(wZBot)}</b>)</div>
              <div>Đỉnh tường: <b>${wTopLbl}</b> (<b>${fmtCosA(wZTop)}</b>)</div>
              <div>Chiều cao tường: <b>H = ${wEffH.toFixed(2)} m</b> (${Math.round(wEffH * 1000)} mm) • Dài <b>L = ${w.length_m} m</b></div>
            </div>
            <label class="ins-field">Chọn nhanh loại tường<select id="insWPreset" ${dis}>${presetOptsHtml}</select></label>
            <div class="ins-row">
              <label class="ins-field">Chiều dày (mm)<select id="insWTh" ${dis}>${thOpts}</select></label>
              <label class="ins-field">Định vị<select id="insWAlign" ${dis}>${alignOptsHtml(w.align_mode)}</select></label>
            </div>
            <label class="ins-field">Vật liệu tường<select id="insWMat" ${dis}>${matOpts}</select></label>
            <label class="ins-field">Tỷ lệ cửa / lỗ mở (%)<input id="insWOp" type="number" min="0" max="60" step="5" value="${Math.round((w.opening_ratio || 0) * 100)}" ${dis}/></label>
            <label class="ins-field">Chế độ chiều cao tường<select id="insWHMode" ${dis}>
              <option value="auto" ${!isCustH ? "selected" : ""}>📏 Mặc định (Tự trừ dầm: H=${w.auto_height_m || w.eff_height_m}m)</option>
              <option value="custom" ${isCustH ? "selected" : ""}>✏️ Tùy chọn (nhập chiều cao H)</option>
            </select></label>
            ${isCustH ? `<label class="ins-field">Chiều cao tùy chọn H (m)<input id="insWH" type="number" min="0.5" max="6" step="0.1" value="${w.custom_height_m || w.auto_height_m || 2.8}" ${dis}/></label>` : ""}
            <button class="btn danger" id="btnDelWallSeg" ${dis}>🗑️ Xóa tường đoạn này (→ 0mm)</button>
          `;
          if (!state.locked) {
            document.getElementById("insWPreset").onchange = e => {
              const pr = (state.wallPresets || []).find(p => p.key === e.target.value);
              if (!pr) return;
              helpers.pushUndo();
              w.thickness_mm = pr.thickness_mm; w.brick_type = pr.brick_type;
              state.dirty = true; helpers.renderAll();
            };
            document.getElementById("insWTh").onchange = e => { helpers.pushUndo(); w.thickness_mm = Number(e.target.value); state.dirty = true; helpers.renderAll(); };
            document.getElementById("insWAlign").onchange = e => { helpers.pushUndo(); w.align_mode = e.target.value; state.dirty = true; helpers.renderAll(); };
            document.getElementById("insWOp").onchange = e => { helpers.pushUndo(); w.opening_ratio = Math.max(0, Math.min(0.6, Number(e.target.value) / 100.0)); state.dirty = true; helpers.renderAll(); };
            document.getElementById("insWMat").onchange = e => { helpers.pushUndo(); w.brick_type = e.target.value; state.dirty = true; helpers.renderAll(); };
            document.getElementById("insWHMode").onchange = e => {
              helpers.pushUndo();
              w.height_mode = e.target.value;
              if (w.height_mode === "auto") w.custom_height_m = 0;
              else if (!w.custom_height_m || w.custom_height_m <= 0.05) w.custom_height_m = Number(w.auto_height_m || 2.8);
              state.dirty = true; helpers.renderAll();
            };
            const elWh = document.getElementById("insWH");
            if (elWh) elWh.onchange = e => { helpers.pushUndo(); w.custom_height_m = Math.max(0.5, Number(e.target.value) || 2.8); state.dirty = true; helpers.renderAll(); };
            document.getElementById("btnDelWallSeg").onclick = () => deleteSelectedWall(state, helpers);
          }
          return true;
        }
      }
      if (state.selectedKind === "pwall" && state.selectedId) {
        const pw = (state.partitionWalls || []).find(it => it.wall_id === state.selectedId);
        if (pw) {
          const thOpts = [75, 100, 110, 150, 200, 220].map(v => `<option value="${v}" ${v === Number(pw.thickness_mm) ? "selected" : ""}>${v} mm</option>`).join("");
          const matOpts = (state.brickTypes || []).map(k => `<option value="${k}" ${k === pw.brick_type ? "selected" : ""}>${(state.brickLabels || {})[k] || k}</option>`).join("");
          const isCustH = (pw.height_mode === "custom");
          const totGd = Number(((pw.gd_kN_m || 0) * (pw.length_m || 0)).toFixed(1));
          const pwZBot = Number(metaA.z_bot_m != null ? metaA.z_bot_m : 0.0);
          const pwH = Number(pw.height_m || 3.0);
          const pwZTop = Number((pwZBot + pwH).toFixed(2));
          const pwBotLbl = String(metaA.bot_label || state.storyLabel);
          const pwVoid = (pw.bay_mode === "Trống");
          inspector.innerHTML = `
            <div class="ins-title">🏠 Vách / Tường ngăn trên sàn — ${pw.name}</div>
            <div class="${pwVoid ? "ins-warn" : "ins-ok"}">
              <b>${pwVoid ? "⚠️ Đặt trên ô Trống" : "✅ Tải tường ngăn trên sàn FEM"}:</b> Ô <b>${pw.bay_key || "Tự động"}</b> • g_tc = <b>${pw.gk_kN_m || 0}</b> • g_tt = <b>${pw.gd_kN_m || 0} kN/m</b> (Σ = <b>${totGd} kN</b>).
              <div style="margin-top:5px;padding-top:4px;border-top:1px dashed var(--border);font-size:10.2px;line-height:1.4;">
                <div style="font-weight:700;margin-bottom:2px;">⚙️ Mô hình nội lực 2D / 3D:</div>
                <div>• Quy đổi tải tường ngăn thành tải tương đương phân bố đều lên ô sàn đỡ, sau đó truyền về hệ dầm biên ô sàn vào FEM 2D/3D (không mô hình thành vách chịu lực cắt).</div>
              </div>
            </div>
            <div style="font-size:10.6px;padding:6px 8px;border:1px solid var(--border);border-radius:6px;background:rgba(56,189,248,0.06);line-height:1.45;">
              <div style="font-weight:700;color:var(--accent);margin-bottom:2px;">📏 Ràng buộc cao độ tường ngăn</div>
              <div>Chân tường (mặt sàn): <b>${pwBotLbl}</b> (<b>${fmtCosA(pwZBot)}</b>)</div>
              <div>Đỉnh tường (dưới sàn trên): <b>${fmtCosA(pwZTop)}</b></div>
              <div>Chiều cao: <b>H = ${pwH.toFixed(2)} m</b> (${Math.round(pwH * 1000)} mm) • Dài <b>L = ${pw.length_m} m</b></div>
            </div>
            <label class="ins-field">Tên đoạn tường<input id="insPwName" type="text" value="${pw.name}" ${dis}/></label>
            <label class="ins-field">Chọn nhanh loại tường<select id="insPwPreset" ${dis}>${presetOptsHtml}</select></label>
            <div class="ins-row">
              <label class="ins-field">Dày (mm)<select id="insPwTh" ${dis}>${thOpts}</select></label>
              <label class="ins-field">Cửa (%)<input id="insPwOp" type="number" min="0" max="60" step="5" value="${Math.round((pw.opening_ratio || 0) * 100)}" ${dis}/></label>
            </div>
            <label class="ins-field">Vật liệu tường<select id="insPwMat" ${dis}>${matOpts}</select></label>
            <label class="ins-field">Chế độ chiều cao tường<select id="insPwHMode" ${dis}>
              <option value="auto" ${!isCustH ? "selected" : ""}>📏 Mặc định (Tự trừ sàn: H=${pw.auto_height_m || state.defaultPartH || 3.0}m)</option>
              <option value="custom" ${isCustH ? "selected" : ""}>✏️ Tùy chọn (nhập chiều cao H)</option>
            </select></label>
            ${isCustH ? `<label class="ins-field">Chiều cao tùy chọn H (m)<input id="insPwH" type="number" min="0.5" max="6" step="0.1" value="${pw.height_m}" ${dis}/></label>` : ""}
            <button class="btn danger" id="btnDelPwall" ${dis}>🗑️ Xóa tường ngăn này</button>
          `;
          if (!state.locked) {
            document.getElementById("insPwName").onchange = e => { helpers.pushUndo(); pw.name = e.target.value || "Tường ngăn"; state.dirty = true; helpers.renderAll(); };
            document.getElementById("insPwPreset").onchange = e => {
              const pr = (state.wallPresets || []).find(p => p.key === e.target.value);
              if (!pr) return;
              helpers.pushUndo();
              pw.thickness_mm = pr.thickness_mm; pw.brick_type = pr.brick_type;
              state.dirty = true; helpers.renderAll();
            };
            document.getElementById("insPwTh").onchange = e => { helpers.pushUndo(); pw.thickness_mm = Number(e.target.value); state.dirty = true; helpers.renderAll(); };
            document.getElementById("insPwOp").onchange = e => { helpers.pushUndo(); pw.opening_ratio = Math.max(0, Math.min(0.6, Number(e.target.value) / 100.0)); state.dirty = true; helpers.renderAll(); };
            document.getElementById("insPwMat").onchange = e => { helpers.pushUndo(); pw.brick_type = e.target.value; state.dirty = true; helpers.renderAll(); };
            document.getElementById("insPwHMode").onchange = e => {
              helpers.pushUndo();
              pw.height_mode = e.target.value;
              if (pw.height_mode === "auto") pw.height_m = Number(pw.auto_height_m || state.defaultPartH || 3.0);
              state.dirty = true; helpers.renderAll();
            };
            const elPwh = document.getElementById("insPwH");
            if (elPwh) elPwh.onchange = e => { helpers.pushUndo(); pw.height_m = Math.max(0.5, Number(e.target.value) || 2.8); state.dirty = true; helpers.renderAll(); };
            document.getElementById("btnDelPwall").onclick = () => deleteSelectedWall(state, helpers);
          }
          return true;
        }
      }
      const preset = getSelectedWallPreset(state);
      const demoH = (state.wallHeightMode === "custom") ? Number(state.wallCustomH || 2.8) : Number(state.defaultPartH || 3.0);
      const demoLd = calcWallLoadJS(state, demoH, preset.thickness_mm, preset.brick_type, preset.default_opening || 0);
      inspector.innerHTML = `
        <div class="ins-title">🧱 Công cụ Vẽ Tường — ${state.storyLabel}</div>
        <div class="ins-ok">Mẫu đang chọn: <b>${preset.label}</b><br>Tải quy đổi (H=${demoH}m): g_tc=<b>${demoLd.gk}</b> • g_tt=<b>${demoLd.gd} kN/m</b></div>
        <div class="ins-empty">
          • <b>🧱 Vẽ tường:</b> chọn chế độ <b>Vẽ tim / Biên trái / Biên phải</b> (nhấn <b>Space</b> để đảo bên kiểu Revit), chọn <b>Loại tường</b> &amp; <b>Chiều cao</b> (Mặc định / Tùy chọn), click 2 điểm để vẽ lên dầm hoặc chia phòng trên sàn.<br><br>
          • <b>🗑️ Xóa tường:</b> chọn đoạn tường rồi bấm <b>🗑️ Xóa tường</b> (hoặc phím <b>Delete</b>), hoặc bật chế độ tẩy để click xóa nhanh.<br><br>
          • Nhấn <b>🔒 Chốt bản vẽ</b> để xuất <b>Bảng Tải trọng Tường</b> và đưa vào tính nội lực.
        </div>
      `;
      return true;
    }

    if (state.mode === "stairs") {
      const sw = state.stair || {};
      const ev = state.elevator || {};
      const stOpts = Object.entries(state.stairTypeOptions || {}).map(([k, v]) => `<option value="${k}" ${k === sw.stair_type_code ? "selected" : ""}>${v}</option>`).join("");
      const ancOpts = (state.anchorOptions || ["Trái", "Phải", "Dưới", "Trên"]).map(a => `<option value="${a}" ${a === sw.anchor ? "selected" : ""}>${a}</option>`).join("");
      const stZBot = Number(metaA.z_bot_m != null ? metaA.z_bot_m : 0.0);
      const stZTop = Number(metaA.z_top_m != null ? metaA.z_top_m : Number(state.storyHeightM || 3.3));
      const stH = Number(metaA.story_h_m != null ? metaA.story_h_m : Math.max(2.0, stZTop - stZBot));
      const stZMid = Number(metaA.z_landing_m != null ? metaA.z_landing_m : (0.5 * (stZBot + stZTop)));
      const stBotLbl = String(metaA.bot_label || "Sàn tầng dưới");
      const stTopLbl = String(metaA.top_label || "Sàn tầng trên");
      const riserMm = (stH * 1000.0) / Math.max(1, Number(sw.num_steps || 21));
      const strideMm = 2.0 * riserMm + Number(sw.tread_mm || 260);
      const stepOk = (riserMm >= 135 && riserMm <= 195 && strideMm >= 550 && strideMm <= 680);
      const isEvFocus = (state.selectedKind === "elevator" && ev.enabled);
      const zPit = Number(metaA.z_pit_m != null ? metaA.z_pit_m : -(Number(ev.pit_depth_m || 1.4)));
      const zShaftTop = Number(metaA.z_shaft_top_m != null ? metaA.z_shaft_top_m : Number(metaA.total_height_m || stZTop));

      const stFemCard = isEvFocus
        ? `<div class="ins-ok">
             <b>✅ Mô hình Giếng Thang máy FEM:</b> Hố thang ${ev.shaft_w_m || 1.6}×${ev.shaft_l_m || 1.6} m (tải ${ev.capacity_kg || 450} kg, kết cấu ${ev.shaft_type || "khung bao"}).
             <div style="margin-top:5px;padding-top:4px;border-top:1px dashed var(--border);font-size:10.2px;line-height:1.4;">
               <div style="font-weight:700;margin-bottom:2px;">⚙️ Mô hình nội lực 2D / 3D:</div>
               <div>• Trừ lỗ mở giếng thang xuyên các sàn tầng, đặt tải động cơ/cáp phòng máy lên hệ dầm đỉnh giếng tại sàn mái.</div>
               <div>• Trong FEM 3D, nếu chọn lõi vách BTCT sẽ gắn phần tử lõi cứng tham gia chịu gió/động đất; nếu khung cột bao sẽ truyền tải đứng xuống móng hố pít.</div>
             </div>
           </div>
           <div style="font-size:10.6px;padding:6px 8px;border:1px solid var(--border);border-radius:6px;background:rgba(56,189,248,0.06);line-height:1.45;">
             <div style="font-weight:700;color:var(--accent);margin-bottom:2px;">📏 Ràng buộc cao độ giếng thang máy</div>
             <div>Đáy hố pít: <b>${fmtCosA(zPit)}</b> (sâu <b>${Number(ev.pit_depth_m || 1.4).toFixed(2)} m</b>)</div>
             <div>Đỉnh giếng thang: <b>Sàn Mái</b> (<b>${fmtCosA(zShaftTop)}</b>)</div>
             <div>Kích thước thông thủy: <b>${ev.shaft_w_m || 1.6} × ${ev.shaft_l_m || 1.6} m</b></div>
           </div>`
        : `<div class="${!sw.enabled ? "ins-warn info" : (stepOk ? "ins-ok" : "ins-warn planted")}">
             <b>${!sw.enabled ? "ℹ️ Cầu thang đang TẮT" : (stepOk ? "✅ Mô hình Cầu thang FEM" : "⚠️ Kiểm tra kích thước bậc thang")}:</b> Ô <b>${sw.bay_ix}-${sw.bay_iy}</b> • ${sw.num_steps || 21} bậc (h=${Math.round(riserMm)}mm, 2h+b=${Math.round(strideMm)}mm).
             <div style="margin-top:5px;padding-top:4px;border-top:1px dashed var(--border);font-size:10.2px;line-height:1.4;">
               <div style="font-weight:700;margin-bottom:2px;">⚙️ Mô hình nội lực 2D / 3D:</div>
               <div>• Tự động <b>trừ diện tích lỗ mở thang</b> khỏi ô sàn để không đếm trùng tải bản sàn.</div>
               <div>• Tính bản thang &amp; chiếu nghỉ theo phương <b>${sw.span_direction === "X" ? "Ngang X" : "Dọc Y"}</b>, truyền phản lực gối thang lên <b>dầm chiếu tới</b> (cốt sàn) và <b>dầm chiếu nghỉ</b> (cốt giữa tầng) vào FEM 2D/3D.</div>
             </div>
           </div>
           <div style="font-size:10.6px;padding:6px 8px;border:1px solid var(--border);border-radius:6px;background:rgba(56,189,248,0.06);line-height:1.45;">
             <div style="font-weight:700;color:var(--accent);margin-bottom:2px;">📏 Ràng buộc cao độ cầu thang</div>
             <div>Sàn xuất phát: <b>${stBotLbl}</b> (<b>${fmtCosA(stZBot)}</b>)</div>
             <div>Chiếu nghỉ (dầm giữa tầng): <b>${fmtCosA(stZMid)}</b> (dầm h=${sw.landing_beam_h_mm || 300}mm)</div>
             <div>Sàn đích (chiếu tới): <b>${stTopLbl}</b> (<b>${fmtCosA(stZTop)}</b>) • <b>H = ${stH.toFixed(2)} m</b></div>
           </div>`;

      inspector.innerHTML = `
        <div class="ins-title">${isEvFocus ? "🛗 Giếng Thang máy" : `🪜 Cầu thang bộ — Ô ${sw.bay_ix}-${sw.bay_iy}`}</div>
        ${stFemCard}
        <div style="font-size:10px;color:var(--muted);">💡 Click bất kỳ <b>ô lưới</b> trên bản vẽ để dời ô Cầu thang, hoặc click khối <b>TM</b> để xem thông số Thang máy.</div>
        <label class="ins-field"><input id="insSwEn" type="checkbox" ${sw.enabled ? "checked" : ""} ${dis}/> Bật Cầu thang bộ (Ô ${sw.bay_ix}-${sw.bay_iy})</label>
        <label class="ins-field">Dạng cầu thang<select id="insSwType" ${dis}>${stOpts}</select></label>
        <div class="ins-row">
          <label class="ins-field">Phương vế<select id="insSwDir" ${dis}><option value="Y" ${sw.span_direction === "Y" ? "selected" : ""}>Dọc Y</option><option value="X" ${sw.span_direction === "X" ? "selected" : ""}>Ngang X</option></select></label>
          <label class="ins-field">Neo mép<select id="insSwAnc" ${dis}>${ancOpts}</select></label>
        </div>
        <label class="ins-field"><input id="insSwFull" type="checkbox" ${sw.full_bay ? "checked" : ""} ${dis}/> Chiếm trọn ô lưới</label>
        <div class="ins-row">
          <label class="ins-field">Rộng X (m)<input id="insSwW" type="number" step="0.1" min="0.8" max="8" value="${sw.width_m || 2.4}" ${dis || (sw.full_bay ? "disabled" : "")}/></label>
          <label class="ins-field">Dài Y (m)<input id="insSwL" type="number" step="0.1" min="0.8" max="8" value="${sw.length_m || 4.0}" ${dis || (sw.full_bay ? "disabled" : "")}/></label>
        </div>
        <div class="ins-row">
          <label class="ins-field">Số bậc<input id="insSwSteps" type="number" step="2" min="13" max="31" value="${sw.num_steps || 21}" ${dis}/></label>
          <label class="ins-field">Bản (mm)<input id="insSwWaist" type="number" step="10" min="100" max="220" value="${sw.waist_mm || 130}" ${dis}/></label>
        </div>
        <hr style="border:0;border-top:1px solid var(--border);margin:4px 0;"/>
        <label class="ins-field"><input id="insEvEn" type="checkbox" ${ev.enabled ? "checked" : ""} ${dis}/> 🛗 Bật Thang máy (${ev.shaft_w_m || 1.6}×${ev.shaft_l_m || 1.6}m)</label>
      `;
      if (!state.locked) {
        document.getElementById("insSwEn").onchange = e => { helpers.pushUndo(); sw.enabled = e.target.checked; state.dirty = true; helpers.renderAll(); };
        document.getElementById("insSwType").onchange = e => { helpers.pushUndo(); sw.stair_type_code = e.target.value; state.dirty = true; helpers.renderAll(); };
        document.getElementById("insSwDir").onchange = e => { helpers.pushUndo(); sw.span_direction = e.target.value; state.dirty = true; helpers.renderAll(); };
        document.getElementById("insSwAnc").onchange = e => { helpers.pushUndo(); sw.anchor = e.target.value; state.dirty = true; helpers.renderAll(); };
        document.getElementById("insSwFull").onchange = e => { helpers.pushUndo(); sw.full_bay = e.target.checked; state.dirty = true; helpers.renderAll(); };
        document.getElementById("insSwW").onchange = e => { helpers.pushUndo(); sw.width_m = Math.max(0.8, Number(e.target.value) || 2.4); state.dirty = true; helpers.renderAll(); };
        document.getElementById("insSwL").onchange = e => { helpers.pushUndo(); sw.length_m = Math.max(0.8, Number(e.target.value) || 4.0); state.dirty = true; helpers.renderAll(); };
        document.getElementById("insSwSteps").onchange = e => { helpers.pushUndo(); sw.num_steps = Number(e.target.value) || 21; state.dirty = true; helpers.renderAll(); };
        document.getElementById("insSwWaist").onchange = e => { helpers.pushUndo(); sw.waist_mm = Number(e.target.value) || 130; state.dirty = true; helpers.renderAll(); };
        document.getElementById("insEvEn").onchange = e => { helpers.pushUndo(); ev.enabled = e.target.checked; ev.rect = null; state.dirty = true; helpers.renderAll(); };
      }
      return true;
    }

    if (state.mode === "substructure") {
      if (state.selectedKind === "fnd" && state.selectedId) {
        const f = (state.foundations || []).find(it => it.uid === state.selectedId);
        if (f) {
          const isPile = (f.type === "pile");
          const hmM = Number(f.hm_m || (isPile ? 0.7 : 0.5));
          const fEx = Number(f.ecc_x_m || 0), fEy = Number(f.ecc_y_m || 0);
          const isEccFnd = (Math.abs(fEx) > 0.01 || Math.abs(fEy) > 0.01);
          const zTopFnd = Number(metaA.z_fnd_top_m != null ? metaA.z_fnd_top_m : (metaA.z_tie_m != null ? metaA.z_tie_m : -1.0));
          const zBotFnd = Number((zTopFnd - hmM).toFixed(2));
          const neckHM = Number(metaA.neck_h_m != null ? metaA.neck_h_m : 1.0);
          const fArea = (Number(f.bx_m || 1.2) * Number(f.by_m || 1.4)).toFixed(2);
          const fFemFeats = [
            metaA.use_ssi_springs
              ? "<b>Gối đáy FEM 2D/3D:</b> Mô hình bằng <b>lò xo đất nền tương tác SSI (6 DOF)</b> tại đáy cổ móng, phản ánh lún lệch giữa các trục."
              : "<b>Gối đáy FEM 2D/3D:</b> Mô hình <b>ngàm cứng (Fixed 6 DOF)</b> tại đỉnh móng/đáy cổ móng; xuất nội lực chân cột (N, Mx, My, Qx, Qy) sang Bước 4 kiểm tra móng.",
            isPile
              ? `<b>Thiết kế Đài ${f.n_piles || 2} cọc:</b> Phân phối phản lực dọc trục xuống từng cọc theo độ lệch tâm, kiểm tra chọc thủng đài cọc &amp; uốn đài theo TCVN 10304:2025.`
              : `<b>Thiết kế Đế móng nông (${f.bx_m || 1.2}×${f.by_m || 1.4} m):</b> Kiểm tra áp lực đáy p_max/p_tb ≤ R, lún S ≤ [S], chọc thủng &amp; cốt thép đáy theo TCVN 9362 / TCVN 5574:2018.`
          ];
          if (isEccFnd) {
            fFemFeats.push(`<b>Móng lệch tâm biên (ex=${fEx.toFixed(2)}m, ey=${fEy.toFixed(2)}m):</b> Phát sinh mô-men lệch tâm ΔM = N·e — phối hợp hệ Giằng móng / Đà kiềng cân bằng mô-men.`);
          }
          inspector.innerHTML = `
            <div class="ins-title">⚓ ${f.name} — Trục ${f.axis_id}</div>
            <div class="${isEccFnd ? "ins-warn info" : "ins-ok"}">
              <b>${isEccFnd ? "🧭 Móng lệch tâm biên FEM" : "✅ Liên kết đáy móng FEM"}:</b> ${isPile ? `Đài ${f.n_piles || 2} cọc` : `${state.foundationType || "Móng nông"}`} tại trục <b>${f.axis_id}</b>.
              <div style="margin-top:5px;padding-top:4px;border-top:1px dashed var(--border);font-size:10.2px;line-height:1.4;">
                <div style="font-weight:700;margin-bottom:2px;">⚙️ Mô hình nội lực 2D / 3D:</div>
                ${fFemFeats.map(ft => `<div>• ${ft}</div>`).join("")}
              </div>
            </div>
            <div style="font-size:10.6px;padding:6px 8px;border:1px solid var(--border);border-radius:6px;background:rgba(56,189,248,0.06);line-height:1.45;">
              <div style="font-weight:700;color:var(--accent);margin-bottom:2px;">📏 Ràng buộc cao độ móng</div>
              <div>Đỉnh móng / đài (chân cổ móng): <b>${fmtCosA(zTopFnd)}</b></div>
              <div>Đáy móng / đài (cốt đặt móng): <b>${fmtCosA(zBotFnd)}</b></div>
              <div>Chiều cao đài/móng: <b>H = ${hmM.toFixed(2)} m</b> (${Math.round(hmM * 1000)} mm) • Cổ móng: <b>${neckHM.toFixed(2)} m</b></div>
              <div>Mặt bằng: <b>${Number(f.bx_m || 1.2).toFixed(2)} × ${Number(f.by_m || 1.4).toFixed(2)} m</b> (${fArea} m²)</div>
            </div>
            <label class="ins-field"><input id="insFAct" type="checkbox" ${f.active !== false ? "checked" : ""} ${dis}/> Kích hoạt móng này</label>
            ${isPile
              ? `<div class="ins-row"><label class="ins-field">Số cọc<input id="insFNp" type="number" min="1" max="9" step="1" value="${f.n_piles || 2}" ${dis}/></label><label class="ins-field">H đài (m)<input id="insFH" type="number" min="0.4" max="2" step="0.05" value="${f.hm_m || 0.7}" ${dis}/></label></div>`
              : `<div class="ins-row"><label class="ins-field">Rộng Bx (m)<input id="insFBx" type="number" min="0.6" max="5" step="0.1" value="${f.bx_m || 1.2}" ${dis}/></label><label class="ins-field">Dài By (m)<input id="insFBy" type="number" min="0.6" max="5" step="0.1" value="${f.by_m || 1.4}" ${dis}/></label></div><label class="ins-field">Chiều cao H (m)<input id="insFH" type="number" min="0.3" max="2" step="0.05" value="${f.hm_m || 0.5}" ${dis}/></label>`
            }
            <div class="ins-row">
              <label class="ins-field">Lệch tâm ex (m)<input id="insFEx" type="number" min="-2" max="2" step="0.05" value="${f.ecc_x_m || 0}" ${dis}/></label>
              <label class="ins-field">Lệch tâm ey (m)<input id="insFEy" type="number" min="-2" max="2" step="0.05" value="${f.ecc_y_m || 0}" ${dis}/></label>
            </div>
          `;
          if (!state.locked) {
            document.getElementById("insFAct").onchange = e => { helpers.pushUndo(); f.active = e.target.checked; state.dirty = true; helpers.renderAll(); };
            document.getElementById("insFH").onchange = e => { helpers.pushUndo(); f.hm_m = Math.max(0.3, Number(e.target.value) || 0.6); state.dirty = true; helpers.renderAll(); };
            document.getElementById("insFEx").onchange = e => { helpers.pushUndo(); f.ecc_x_m = Number(e.target.value) || 0; state.dirty = true; helpers.renderAll(); };
            document.getElementById("insFEy").onchange = e => { helpers.pushUndo(); f.ecc_y_m = Number(e.target.value) || 0; state.dirty = true; helpers.renderAll(); };
            if (isPile) {
              document.getElementById("insFNp").onchange = e => { helpers.pushUndo(); f.n_piles = Math.max(1, Math.min(9, Number(e.target.value) || 2)); state.dirty = true; helpers.renderAll(); };
            } else {
              document.getElementById("insFBx").onchange = e => { helpers.pushUndo(); f.bx_m = Math.max(0.6, Number(e.target.value) || 1.2); state.dirty = true; helpers.renderAll(); };
              document.getElementById("insFBy").onchange = e => { helpers.pushUndo(); f.by_m = Math.max(0.6, Number(e.target.value) || 1.4); state.dirty = true; helpers.renderAll(); };
            }
          }
          return true;
        }
      }
      if (state.selectedKind === "tie" && state.selectedId) {
        const tb = (state.tieBeams || []).find(it => it.pair_id === state.selectedId);
        if (tb) {
          const zTieTop = Number(metaA.z_tie_m != null ? metaA.z_tie_m : -1.0);
          const zTieBot = Number((zTieTop - Number(tb.h_mm || 400) / 1000.0).toFixed(2));
          const zDkRef = Number(metaA.z_plinth_m != null ? metaA.z_plinth_m : 0.0);
          const sameEl = Boolean(metaA.same_elevation);
          inspector.innerHTML = `
            <div class="ins-title">🔗 Giằng móng — ${tb.name}</div>
            <div class="${tb.enabled ? "ins-ok" : "ins-warn info"}">
              <b>${tb.enabled ? "✅ Phần tử Giằng móng FEM" : "⬜ Giằng móng đang TẮT"}:</b> Nối trục <b>${tb.node_start} ↔ ${tb.node_end}</b> (L = ${tb.length_m} m).
              <div style="margin-top:5px;padding-top:4px;border-top:1px dashed var(--border);font-size:10.2px;line-height:1.4;">
                <div style="font-weight:700;margin-bottom:2px;">⚙️ Mô hình nội lực 2D / 3D:</div>
                <div>• Khóa liên kết giữa các đài/đế móng, truyền và triệt tiêu mô-men lệch tâm móng biên, hạn chế lún lệch giữa các cột.</div>
                <div>• ${sameEl ? "Đang <b>cùng cao độ với Đà kiềng</b> (cổ móng = 0m): tự động gộp khử trùng thanh, mang đồng thời tải tường tầng 1 và mô-men giằng móng." : `Đặt tách biệt dưới Đà kiềng (Cốt ĐK ${fmtCosA(zDkRef)}), liên kết trực tiếp tại đỉnh đài / chân cổ móng.`}</div>
              </div>
            </div>
            <div style="font-size:10.6px;padding:6px 8px;border:1px solid var(--border);border-radius:6px;background:rgba(56,189,248,0.06);line-height:1.45;">
              <div style="font-weight:700;color:var(--accent);margin-bottom:2px;">📏 Ràng buộc cao độ giằng móng</div>
              <div>Đỉnh giằng móng: <b>${fmtCosA(zTieTop)}</b></div>
              <div>Đáy giằng móng: <b>${fmtCosA(zTieBot)}</b> (tiết diện <b>${tb.b_mm || 200}×${tb.h_mm || 400} mm</b>)</div>
              <div>Chiều dài nhịp: <b>L = ${tb.length_m} m</b> • Cao độ Đà kiềng: <b>${fmtCosA(zDkRef)}</b></div>
            </div>
            <label class="ins-field"><input id="insTbEn" type="checkbox" ${tb.enabled ? "checked" : ""} ${dis}/> Kích hoạt giằng móng này</label>
            <div class="ins-row">
              <label class="ins-field">b (mm)<input id="insTbB" type="number" min="150" max="500" step="50" value="${tb.b_mm || 200}" ${dis}/></label>
              <label class="ins-field">h (mm)<input id="insTbH" type="number" min="200" max="800" step="50" value="${tb.h_mm || 400}" ${dis}/></label>
            </div>
          `;
          if (!state.locked) {
            document.getElementById("insTbEn").onchange = e => { helpers.pushUndo(); tb.enabled = e.target.checked; state.dirty = true; helpers.renderAll(); };
            document.getElementById("insTbB").onchange = e => { helpers.pushUndo(); tb.b_mm = Number(e.target.value) || 200; state.dirty = true; helpers.renderAll(); };
            document.getElementById("insTbH").onchange = e => { helpers.pushUndo(); tb.h_mm = Number(e.target.value) || 400; state.dirty = true; helpers.renderAll(); };
          }
          return true;
        }
      }
      inspector.innerHTML = `
        <div class="ins-title">⚓ Phần ngầm CAD — ${state.foundationType || ""}</div>
        <div class="ins-empty">• Click vào <b>từng Đế móng / Đài cọc</b> để chỉnh kích thước, số cọc, H đài hoặc độ lệch tâm e_x, e_y.<br><br>• Click vào <b>từng đoạn Giằng móng</b> để bật/tắt hoặc đổi b×h.<br><br>• Bấm <b>🩺 Check Model</b> để kiểm tra chồng lấn móng &amp; <b>D+Enter</b> để đo kích thước trực tiếp.</div>
      `;
      return true;
    }
    return false;
  }

  function handleAuxClick(state, wPt, targetEl, snapWorld, shiftKey, helpers) {
    if (state.mode === "walls") {
      if (!state.locked && state.tool === "match") {
        const wg = targetEl.closest && targetEl.closest(".wall-node");
        if (!wg) return true;
        const wid = wg.getAttribute("data-id");
        if (!state.matchSourceId) {
          state.matchSourceId = wid; state.selectedKind = "wall"; state.selectedId = wid;
          helpers.renderAll();
        } else if (state.matchSourceId !== wid) {
          const s = (state.walls || []).find(x => x.segment_id === state.matchSourceId);
          const d = (state.walls || []).find(x => x.segment_id === wid);
          if (s && d) {
            helpers.pushUndo();
            d.thickness_mm = s.thickness_mm; d.opening_ratio = s.opening_ratio;
            d.brick_type = s.brick_type; d.custom_height_m = s.custom_height_m;
            state.selectedKind = "wall"; state.selectedId = wid; state.dirty = true;
            helpers.renderAll();
          }
        }
        return true;
      }
      if (!state.locked && state.tool === "erase") {
        const pwgE = targetEl.closest && targetEl.closest(".pwall-node");
        if (pwgE) {
          state.selectedKind = "pwall"; state.selectedId = pwgE.getAttribute("data-id");
          deleteSelectedWall(state, helpers);
          return true;
        }
        const wgE = targetEl.closest && targetEl.closest(".wall-node");
        if (wgE) {
          state.selectedKind = "wall"; state.selectedId = wgE.getAttribute("data-id");
          deleteSelectedWall(state, helpers);
          return true;
        }
        return true;
      }
      if (!state.locked && state.tool === "add") {
        let sn = snapWorld(wPt.xM, wPt.yM, null);
        if (!state.wallDrawStart) {
          state.wallDrawStart = { xM: sn.xM, yM: sn.yM };
          state.wallDrawHover = { xM: sn.xM, yM: sn.yM };
          helpers.renderAll();
          return true;
        }
        if ((state.ortho || shiftKey) && window.CadOsnapTools) sn = window.CadOsnapTools.applyOrtho(state.wallDrawStart, sn, true);
        const preset = getSelectedWallPreset(state);
        const cl = computeRevitWallCenterline(state.wallDrawStart, sn, preset.thickness_mm, state.wallAlignMode);
        if (cl.lenM >= 0.35) {
          const isCust = (state.wallHeightMode === "custom");
          const custH = isCust ? Math.max(0.5, Number(state.wallCustomH || 2.8)) : 0.0;
          const dx = cl.x2 - cl.x1, dy = cl.y2 - cl.y1, L = Math.hypot(dx, dy);
          const ux = dx / L, uy = dy / L;
          // Kiểm tra đa nhiệm: nếu vẽ dọc theo 1 hoặc nhiều đoạn dầm khung/đà kiềng -> gán trực tiếp lên tường trên dầm!
          const matchedBeams = [];
          (state.walls || []).forEach(w => {
            const wdx = w.x2_m - w.x1_m, wdy = w.y2_m - w.y1_m, wL = Math.hypot(wdx, wdy);
            if (wL < 0.2) return;
            const dot = Math.abs((wdx / wL) * ux + (wdy / wL) * uy);
            if (dot < 0.96) return;
            const mx = 0.5 * (w.x1_m + w.x2_m), my = 0.5 * (w.y1_m + w.y2_m);
            const perp = Math.abs((mx - cl.x1) * (-uy) + (my - cl.y1) * ux);
            if (perp > 0.28) return;
            const t1 = (w.x1_m - cl.x1) * ux + (w.y1_m - cl.y1) * uy;
            const t2 = (w.x2_m - cl.x1) * ux + (w.y2_m - cl.y1) * uy;
            const ov = Math.min(L, Math.max(t1, t2)) - Math.max(0, Math.min(t1, t2));
            if (ov >= Math.min(0.45, 0.45 * wL)) matchedBeams.push(w);
          });

          helpers.pushUndo();
          if (matchedBeams.length > 0) {
            matchedBeams.forEach(w => {
              w.thickness_mm = preset.thickness_mm;
              w.brick_type = preset.brick_type;
              w.opening_ratio = Number(preset.default_opening || 0);
              w.align_mode = state.wallAlignMode || "center";
              w.height_mode = isCust ? "custom" : "auto";
              w.custom_height_m = custH;
            });
            const lastW = matchedBeams[matchedBeams.length - 1];
            state.selectedKind = "wall"; state.selectedId = lastW.segment_id; state.dirty = true;
          } else {
            const wid = `SPW-${state.storyIndex}-${(state.partitionWalls || []).length + 1}-${Date.now() % 10000}`;
            const defH = Number(state.defaultPartH || Math.max(1.0, (state.storyHeightM || 3.3) - 0.12));
            state.partitionWalls.push({
              wall_id: wid,
              bay_key: "",
              name: `Vách ${(state.partitionWalls || []).length + 1}`,
              orientation: Math.abs(dx) >= Math.abs(dy) ? "X" : "Y",
              offset_ratio: 0.5,
              length_m: cl.lenM,
              height_mode: isCust ? "custom" : "auto",
              auto_height_m: defH,
              height_m: isCust ? custH : defH,
              thickness_mm: preset.thickness_mm,
              opening_ratio: Number(preset.default_opening || 0),
              brick_type: preset.brick_type,
              align_mode: state.wallAlignMode || "center",
              x1_m: cl.x1, y1_m: cl.y1,
              x2_m: cl.x2, y2_m: cl.y2
            });
            state.selectedKind = "pwall"; state.selectedId = wid; state.dirty = true;
          }
        }
        state.wallDrawStart = null; state.wallDrawHover = null;
        helpers.renderAll();
        return true;
      }
      const pwg = targetEl.closest && targetEl.closest(".pwall-node");
      if (pwg) { state.selectedKind = "pwall"; state.selectedId = pwg.getAttribute("data-id"); helpers.renderAll(); return true; }
      const wg = targetEl.closest && targetEl.closest(".wall-node");
      if (wg) { state.selectedKind = "wall"; state.selectedId = wg.getAttribute("data-id"); helpers.renderAll(); return true; }
      state.selectedKind = null; state.selectedId = null; helpers.renderAll();
      return true;
    }

    if (state.mode === "stairs") {
      const evg = targetEl.closest && targetEl.closest(".elev-obj-node");
      if (evg) { state.selectedKind = "elevator"; state.selectedId = "elev"; helpers.renderAll(); return true; }
      const swg = targetEl.closest && targetEl.closest(".stair-obj-node");
      if (swg) { state.selectedKind = "stair"; state.selectedId = "stair"; helpers.renderAll(); return true; }
      const bg = targetEl.closest && targetEl.closest(".stair-bay-node");
      if (bg && !state.locked && state.stair) {
        const ix = Number(bg.getAttribute("data-ix")), iy = Number(bg.getAttribute("data-iy"));
        helpers.pushUndo();
        state.stair.enabled = true; state.stair.bay_ix = ix; state.stair.bay_iy = iy; state.stair.rect = null;
        if (state.elevator && state.elevator.inside_stair_u3) state.elevator.rect = null;
        state.selectedKind = "stair"; state.selectedId = "stair"; state.dirty = true;
        helpers.renderAll();
        return true;
      }
      return true;
    }

    if (state.mode === "substructure") {
      const fg = targetEl.closest && targetEl.closest(".fnd-node");
      if (fg) { state.selectedKind = "fnd"; state.selectedId = fg.getAttribute("data-id"); helpers.renderAll(); return true; }
      const tg = targetEl.closest && targetEl.closest(".tie-node");
      if (tg) { state.selectedKind = "tie"; state.selectedId = tg.getAttribute("data-id"); helpers.renderAll(); return true; }
      state.selectedKind = null; state.selectedId = null; helpers.renderAll();
      return true;
    }
    return false;
  }

  function handleAuxHover(state, wPt, snapWorld, shiftKey, renderSVGOnly) {
    if (state.mode === "walls" && !state.locked && state.tool === "add" && state.wallDrawStart) {
      let sn = snapWorld(wPt.xM, wPt.yM, null);
      if ((state.ortho || shiftKey) && window.CadOsnapTools) sn = window.CadOsnapTools.applyOrtho(state.wallDrawStart, sn, true);
      state.wallDrawHover = { xM: sn.xM, yM: sn.yM };
      renderSVGOnly();
      return true;
    }
    return false;
  }

  function runAuxCheckModelJS(state) {
    const issues = [];
    const femReasons = [];
    if (state.mode === "walls") {
      (state.walls || []).forEach(w => {
        if (Number(w.thickness_mm || 0) > 0 && !w.beam_active) {
          issues.push({ code: "AUD-WALL-NOBM", severity: "warning", id: w.segment_id, title: `Tường ${w.span_name} (${w.thickness_mm}mm) đặt lên dầm đang tắt`, detail: "Hãy bật lại dầm ở Tab 2 hoặc đưa chiều dày tường về 0 mm.", fixable: false });
        }
      });
      (state.partitionWalls || []).forEach(pw => {
        if (pw.bay_mode === "Trống") {
          issues.push({ code: "AUD-PW-VOID", severity: "warning", id: pw.wall_id, title: `Tường ngăn '${pw.name}' đặt trên ô Trống`, detail: "Ô sàn không có bản đỡ — kiểm tra lại vị trí tường ngăn.", fixable: false });
        }
      });
    } else if (state.mode === "stairs") {
      const sw = state.stair;
      if (sw && sw.enabled) {
        const riserMm = ((state.storyHeightM || 3.3) * 1000.0) / Math.max(1, sw.num_steps || 21);
        const stride = 2.0 * riserMm + Number(sw.tread_mm || 260);
        if (riserMm < 135 || riserMm > 195 || stride < 550 || stride > 680) {
          issues.push({ code: "AUD-STAIR-STEP", severity: "warning", id: "stair", title: `Bậc thang h=${Math.round(riserMm)}mm, 2h+b=${Math.round(stride)}mm ngoài vùng tối ưu`, detail: "TCVN 13967 khuyến nghị 2h+b trong khoảng 550–680 mm.", fixable: false });
        }
      }
      if (state.elevator && state.elevator.enabled) {
        femReasons.push("Có Thang máy gia đình — nên dùng FEM 3D (6 DOF) để xét độ cứng lõi.");
      }
    } else if (state.mode === "substructure") {
      const activeF = (state.foundations || []).filter(f => f.active !== false);
      for (let i = 0; i < activeF.length; i++) {
        const a = activeF[i];
        const ax0 = a.x_m + a.ecc_x_m - 0.5 * a.bx_m, ax1 = a.x_m + a.ecc_x_m + 0.5 * a.bx_m;
        const ay0 = a.y_m + a.ecc_y_m - 0.5 * a.by_m, ay1 = a.y_m + a.ecc_y_m + 0.5 * a.by_m;
        for (let j = i + 1; j < activeF.length; j++) {
          const b = activeF[j];
          const bx0 = b.x_m + b.ecc_x_m - 0.5 * b.bx_m, bx1 = b.x_m + b.ecc_x_m + 0.5 * b.bx_m;
          const by0 = b.y_m + b.ecc_y_m - 0.5 * b.by_m, by1 = b.y_m + b.ecc_y_m + 0.5 * b.by_m;
          const ox = Math.min(ax1, bx1) - Math.max(ax0, bx0);
          const oy = Math.min(ay1, by1) - Math.max(ay0, by0);
          if (ox > 0.03 && oy > 0.03) {
            issues.push({ code: "AUD-FND-OVERLAP", severity: "warning", id: a.uid, title: `Móng ${a.name} chồng lấn ${b.name} (${Math.round(ox * 1000)}×${Math.round(oy * 1000)}mm)`, detail: "Cân nhắc giảm kích thước, dịch lệch tâm hoặc gộp móng chung.", fixable: false });
          }
        }
      }
    }
    return {
      issues,
      errorCount: issues.filter(i => i.severity === "error").length,
      warnCount: issues.filter(i => i.severity === "warning").length,
      fixableCount: 0,
      femAdvice: femReasons.length ? "3D_RECOMMENDED" : "2D_OK",
      femReasons
    };
  }

  function renderAuxAnalyticalSVG(state, worldToSvg) {
    let out = [];
    const pillBg = state.dark ? "rgba(8,15,28,0.92)" : "rgba(255,255,255,0.94)";
    if (state.mode === "walls") {
      (state.walls || []).forEach(w => {
        if (Number(w.thickness_mm || 0) <= 0 || !w.beam_active) return;
        const p1 = worldToSvg(w.x1_m, w.y1_m), p2 = worldToSvg(w.x2_m, w.y2_m);
        const mx = 0.5 * (p1.x + p2.x), my = 0.5 * (p1.y + p2.y);
        out.push(`<line x1="${p1.x}" y1="${p1.y}" x2="${p2.x}" y2="${p2.y}" stroke="#facc15" stroke-width="2.0" stroke-dasharray="4 2"/>`);
        out.push(`<rect x="${mx - 28}" y="${my + 6}" width="56" height="13" rx="3" fill="${pillBg}" stroke="#facc15" stroke-width="0.8"/>`);
        out.push(`<text x="${mx}" y="${my + 15.5}" text-anchor="middle" fill="#facc15" font-size="7.8" font-weight="800">${w.gd_kN_m} kN/m</text>`);
      });
    } else if (state.mode === "stairs" && state.stair && state.stair.enabled && state.stair.rect) {
      const r = state.stair.rect;
      const mid = worldToSvg(0.5 * (r[0] + r[2]), 0.5 * (r[1] + r[3]));
      const a = (state.stair.span_direction === "Y") ? worldToSvg(0.5 * (r[0] + r[2]), r[1]) : worldToSvg(r[0], 0.5 * (r[1] + r[3]));
      const b = (state.stair.span_direction === "Y") ? worldToSvg(0.5 * (r[0] + r[2]), r[3]) : worldToSvg(r[2], 0.5 * (r[1] + r[3]));
      out.push(`<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="#facc15" stroke-width="2.4" stroke-dasharray="6 3"/>`);
      out.push(`<circle cx="${a.x}" cy="${a.y}" r="4.5" fill="#22c55e"/><circle cx="${b.x}" cy="${b.y}" r="4.5" fill="#22c55e"/>`);
      out.push(`<circle cx="${mid.x}" cy="${mid.y}" r="3.5" fill="#facc15"/>`);
    } else if (state.mode === "substructure") {
      (state.foundations || []).forEach(f => {
        if (f.active === false) return;
        const pc = worldToSvg(f.x_m, f.y_m);
        const pf = worldToSvg(f.x_m + f.ecc_x_m, f.y_m + f.ecc_y_m);
        if (Math.hypot(pf.x - pc.x, pf.y - pc.y) > 2) {
          out.push(`<line x1="${pc.x}" y1="${pc.y}" x2="${pf.x}" y2="${pf.y}" stroke="#facc15" stroke-width="2.0"/>`);
          out.push(`<circle cx="${pf.x}" cy="${pf.y}" r="3.8" fill="#fb923c"/>`);
        }
        out.push(`<circle cx="${pc.x}" cy="${pc.y}" r="4.2" fill="#22c55e" stroke="#0f172a" stroke-width="1"/>`);
      });
      (state.tieBeams || []).forEach(tb => {
        if (!tb.enabled) return;
        const p1 = worldToSvg(tb.x1_m, tb.y1_m), p2 = worldToSvg(tb.x2_m, tb.y2_m);
        out.push(`<line x1="${p1.x}" y1="${p1.y}" x2="${p2.x}" y2="${p2.y}" stroke="#38bdf8" stroke-width="2.2"/>`);
      });
    }
    return out.join("");
  }

  window.StructAuxCadLayer = {
    calcWallLoadJS,
    computeRevitWallCenterline,
    deleteSelectedWall,
    renderWallsSVG,
    renderStairsSVG,
    renderSubstructureSVG,
    renderAuxInspector,
    handleAuxClick,
    handleAuxHover,
    runAuxCheckModelJS,
    renderAuxAnalyticalSVG
  };
})();
