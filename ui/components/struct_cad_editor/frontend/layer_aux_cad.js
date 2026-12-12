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
    // Pháp tuyến hướng sang BÊN PHẢI theo hướng kéo trên màn hình (đúng cho cả Ngang và Dọc)
    const rx = dy / L, ry = -dx / L;
    const halfTh = (Number(thMm || 100) / 1000.0) * 0.5;
    let off = 0.0;
    if (alignMode === "edge_left") off = -halfTh;
    else if (alignMode === "edge_right") off = +halfTh;
    return {
      x1: Number((pStart.xM + rx * off).toFixed(3)),
      y1: Number((pStart.yM + ry * off).toFixed(3)),
      x2: Number((pEnd.xM + rx * off).toFixed(3)),
      y2: Number((pEnd.yM + ry * off).toFixed(3)),
      lenM: Number(L.toFixed(2))
    };
  }

  function resolveWallAlignForBeam(w, cl, fallbackAlign) {
    const wdx = w.x2_m - w.x1_m, wdy = w.y2_m - w.y1_m, wL = Math.hypot(wdx, wdy);
    if (wL < 1e-4) return fallbackAlign || "center";
    const wrx = wdy / wL, wry = -wdx / wL;
    const clMx = 0.5 * (cl.x1 + cl.x2), clMy = 0.5 * (cl.y1 + cl.y2);
    const wMx = 0.5 * (w.x1_m + w.x2_m), wMy = 0.5 * (w.y1_m + w.y2_m);
    const signed = (clMx - wMx) * wrx + (clMy - wMy) * wry;
    const tolCenter = (fallbackAlign === "center") ? 0.025 : 0.012;
    if (Math.abs(signed) < tolCenter) return "center";
    return signed > 0 ? "edge_right" : "edge_left";
  }

  function detectWallOverlapJS(state, cl) {
    const dx = cl.x2 - cl.x1, dy = cl.y2 - cl.y1, L = Math.hypot(dx, dy);
    if (L < 0.2) return { hasOverlap: false, beamConflicts: [], beamEmpty: [], pwallConflicts: [] };
    const ux = dx / L, uy = dy / L;
    const beamConflicts = [];
    const beamEmpty = [];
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
      if (ov >= Math.min(0.45, 0.45 * wL)) {
        if (Number(w.thickness_mm || 0) > 0) beamConflicts.push(w);
        else beamEmpty.push(w);
      }
    });
    const pwallConflicts = [];
    (state.partitionWalls || []).forEach(pw => {
      const pdx = pw.x2_m - pw.x1_m, pdy = pw.y2_m - pw.y1_m, pL = Math.hypot(pdx, pdy);
      if (pL < 0.2) return;
      const dot = Math.abs((pdx / pL) * ux + (pdy / pL) * uy);
      if (dot < 0.96) return;
      const pmx = 0.5 * (pw.x1_m + pw.x2_m), pmy = 0.5 * (pw.y1_m + pw.y2_m);
      const perp = Math.abs((pmx - cl.x1) * (-uy) + (pmy - cl.y1) * ux);
      if (perp > 0.22) return;
      const t1 = (pw.x1_m - cl.x1) * ux + (pw.y1_m - cl.y1) * uy;
      const t2 = (pw.x2_m - cl.x1) * ux + (pw.y2_m - cl.y1) * uy;
      const ov = Math.min(L, Math.max(t1, t2)) - Math.max(0, Math.min(t1, t2));
      if (ov >= Math.min(0.25, 0.40 * pL)) pwallConflicts.push(pw);
    });
    return {
      hasOverlap: beamConflicts.length > 0 || pwallConflicts.length > 0,
      beamConflicts,
      beamEmpty,
      pwallConflicts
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
          const shiftM = Math.abs(bMm - th) * 0.5 / 1000.0;
          const sgn = (w.align_mode === "edge_left") ? -1.0 : 1.0;
          const wrx = dy / L, wry = -dx / L;
          wx1 += wrx * shiftM * sgn; wy1 += wry * shiftM * sgn;
          wx2 += wrx * shiftM * sgn; wy2 += wry * shiftM * sgn;
        }
      }
      const p1 = worldToSvg(wx1, wy1), p2 = worldToSvg(wx2, wy2);
      const lenPx = Math.hypot(p2.x - p1.x, p2.y - p1.y);
      if (lenPx < 2) return;
      if (th >= 200) cnt200 += 1;
      else if (th > 0) cnt100 += 1;
      if (th > 0) totLen += Number(w.length_m || 0);

      const isSel = (state.selectedKind === "wall" && state.selectedId === w.segment_id) || (state.tool === "match" && state.matchSourceId === w.segment_id);
      const wPx = th > 0 ? Math.max(4.0, (th / 1000.0) * PX_M) : 4.0;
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
      const wPx = Math.max(4.0, (Number(pw.thickness_mm || 100) / 1000.0) * PX_M);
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
      const ovPre = detectWallOverlapJS(state, cl);
      const loc1 = worldToSvg(state.wallDrawStart.xM, state.wallDrawStart.yM);
      const loc2 = worldToSvg(state.wallDrawHover.xM, state.wallDrawHover.yM);
      const c1 = worldToSvg(cl.x1, cl.y1), c2 = worldToSvg(cl.x2, cl.y2);
      const lenPx = Math.hypot(c2.x - c1.x, c2.y - c1.y);
      const mx = 0.5 * (c1.x + c2.x), my = 0.5 * (c1.y + c2.y);
      const ang = Math.atan2(c2.y - c1.y, c2.x - c1.x) * (180.0 / Math.PI);
      const wPx = Math.max(4.0, (preset.thickness_mm / 1000.0) * PX_M);
      const dMm = Math.round(cl.lenM * 1000);
      const alTag = state.wallAlignMode === "edge_left" ? "Biên trái" : (state.wallAlignMode === "edge_right" ? "Biên phải" : "Tim");
      const preCol = ovPre.hasOverlap ? "#ef4444" : (preset.color || "#f97316");
      const preTxtCol = ovPre.hasOverlap ? "#f87171" : "#facc15";
      const ovNames = [
        ...ovPre.beamConflicts.map(w => w.span_name),
        ...ovPre.pwallConflicts.map(pw => pw.name)
      ].slice(0, 2).join(", ");
      const preLabel = ovPre.hasOverlap
        ? `⚠️ TRÙNG TƯỜNG (${ovNames}) • L=${dMm}mm`
        : `L=${dMm}mm • ${wallShortTag(preset.thickness_mm, preset.brick_type, 0)} • ${alTag} (Space đổi bên)`;
      parts.push(`<g pointer-events="none">
        <g transform="translate(${mx},${my}) rotate(${ang})">
          <rect x="${-lenPx * 0.5}" y="${-wPx * 0.5}" width="${lenPx}" height="${wPx}" fill="${preCol}" fill-opacity="${ovPre.hasOverlap ? "0.42" : "0.48"}" stroke="${preCol}" stroke-width="${ovPre.hasOverlap ? "2.0" : "1.5"}" ${ovPre.hasOverlap ? 'stroke-dasharray="5 3"' : ""}/>
        </g>
        <line x1="${loc1.x}" y1="${loc1.y}" x2="${loc2.x}" y2="${loc2.y}" stroke="${preTxtCol}" stroke-width="1.8" stroke-dasharray="5 3"/>
        <circle cx="${loc1.x}" cy="${loc1.y}" r="4.0" fill="${preTxtCol}" stroke="#0f172a" stroke-width="1.1"/>
        <text x="${mx}" y="${my - 10}" text-anchor="middle" fill="${preTxtCol}" font-size="9" font-weight="800">${preLabel}</text>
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
        <rect x="${rx + 2}" y="${ry + 2}" width="${Math.max(4, rw - 4)}" height="${Math.max(4, rh - 4)}" fill="${isSwBay ? 'rgba(250,204,21,0.06)' : 'transparent'}" stroke="${isSwBay ? '#facc15' : 'rgba(148,163,184,0.20)'}" stroke-width="${isSwBay ? 1.3 : 0.7}"/>
        <text x="${rx + rw * 0.5}" y="${ry + rh * 0.5}" text-anchor="middle" fill="${dark ? 'rgba(148,163,184,0.45)' : 'rgba(71,85,105,0.45)'}" font-size="9" font-weight="600" pointer-events="none">${b.label}</text>
      </g>`);
    });

    parts.push(renderSupportFrameSVG(state, worldToSvg, dark));

    // Làm nổi bật Dầm chiếu tới (DT - cam, click để neo nhanh) và Dầm chân thang (CT - hồng)
    const dtBeams = state.dtBeams || [];
    const ctBeams = state.ctBeams || [];
    const curDtId = (state.stair && state.stair.landing_dt_beam_id) ? String(state.stair.landing_dt_beam_id) : "";
    const drawStairRefBeam = (bm, role) => {
      const a = worldToSvg(bm.x1_m, bm.y1_m), b = worldToSvg(bm.x2_m, bm.y2_m);
      const lPx = Math.hypot(b.x - a.x, b.y - a.y);
      if (lPx < 4) return;
      const mx = 0.5 * (a.x + b.x), my = 0.5 * (a.y + b.y);
      const ang = Math.atan2(b.y - a.y, b.x - a.x) * (180.0 / Math.PI);
      const isDt = (role === "DT");
      const isLinked = isDt && curDtId && String(bm.beam_id) === curDtId;
      const col = isDt ? "#f59e0b" : "#ec4899";
      const wPx = Math.max(9, (Number(bm.b_mm || 200) / 1000.0) * (state.PX_M || 64));
      parts.push(`<g class="${isDt ? "stair-dt-beam-node" : "stair-ct-beam-node"}" data-beam-id="${bm.beam_id}" style="cursor:${isDt ? "pointer" : "default"};">
        <g transform="translate(${mx},${my}) rotate(${ang})">
          <rect x="${-lPx * 0.5}" y="${-wPx * 0.5}" width="${lPx}" height="${wPx}" fill="${col}" fill-opacity="${isLinked ? 0.58 : 0.34}" stroke="${isLinked ? "#fef08a" : col}" stroke-width="${isLinked ? 2.4 : 1.5}"/>
        </g>
        <rect x="${mx - 28}" y="${my - 9}" width="56" height="16" rx="3" fill="${pillBg}" stroke="${col}" stroke-width="1.1"/>
        <text x="${mx}" y="${my + 2.5}" text-anchor="middle" fill="${isDt ? "#fbbf24" : "#f472b6"}" font-size="8.2" font-weight="800">${role}: ${bm.label || bm.beam_id}</text>
      </g>`);
    };
    ctBeams.forEach(bm => drawStairRefBeam(bm, "CT"));
    dtBeams.forEach(bm => drawStairRefBeam(bm, "DT"));

    function computeStairRectJS(swObj) {
      const totW = Number(state.widthM || 4.5), totL = Number(state.lengthM || 16.5);
      const w = Math.max(0.8, Math.min(Number(swObj.width_m || 2.4), totW));
      const l = Math.max(0.8, Math.min(Number(swObj.length_m || 4.0), totL));
      const dtId = String(swObj.landing_dt_beam_id || "");
      const dtBm = dtId ? dtBeams.find(b => String(b.beam_id) === dtId) : null;
      const dtAnc = String(swObj.dt_anchor || "Giữa");
      const extSide = (Number(swObj.dt_extend_side || 1) < 0) ? -1 : 1;
      const dtOff = Number(swObj.dt_offset_m || 0.0);

      if (dtBm) {
        const x1 = Number(dtBm.x1_m), y1 = Number(dtBm.y1_m), x2 = Number(dtBm.x2_m), y2 = Number(dtBm.y2_m);
        const halfB = 0.5 * Math.max(0.15, Number(dtBm.b_mm || 200) / 1000.0);
        const isWorldHoriz = Math.abs(y2 - y1) <= Math.abs(x2 - x1);
        let sx0, sy0, sx1, sy1;

        if (isWorldHoriz) {
          const bxMin = Math.min(x1, x2), bxMax = Math.max(x1, x2), by = 0.5 * (y1 + y2);
          if (dtAnc === "Trái") { sx0 = bxMin + dtOff; sx1 = sx0 + w; }
          else if (dtAnc === "Phải") { sx1 = bxMax + dtOff; sx0 = sx1 - w; }
          else { const m = 0.5 * (bxMin + bxMax) + dtOff; sx0 = m - 0.5 * w; sx1 = m + 0.5 * w; }
          if (sx0 < 0) { sx0 = 0; sx1 = Math.min(totW, w); }
          if (sx1 > totW) { sx1 = totW; sx0 = Math.max(0, totW - w); }

          // Bám đúng mép trong của dầm DT (+- halfB), tuyệt đối không tự lật ngược sang phía đối diện
          if (extSide >= 0) {
            sy0 = Math.min(totL - 0.4, by + halfB);
            sy1 = Math.min(totL, sy0 + l);
          } else {
            sy1 = Math.max(0.4, by - halfB);
            sy0 = Math.max(0, sy1 - l);
          }
        } else {
          const byMin = Math.min(y1, y2), byMax = Math.max(y1, y2), bx = 0.5 * (x1 + x2);
          if (dtAnc === "Trái") { sy0 = byMin + dtOff; sy1 = sy0 + l; }
          else if (dtAnc === "Phải") { sy1 = byMax + dtOff; sy0 = sy1 - l; }
          else { const m = 0.5 * (byMin + byMax) + dtOff; sy0 = m - 0.5 * l; sy1 = m + 0.5 * l; }
          if (sy0 < 0) { sy0 = 0; sy1 = Math.min(totL, l); }
          if (sy1 > totL) { sy1 = totL; sy0 = Math.max(0, totL - l); }

          if (extSide >= 0) {
            sx0 = Math.min(totW - 0.4, bx + halfB);
            sx1 = Math.min(totW, sx0 + w);
          } else {
            sx1 = Math.max(0.4, bx - halfB);
            sx0 = Math.max(0, sx1 - w);
          }
        }

        // Xác định chính xác cạnh nào của hình bao SVG tiếp giáp mép dầm DT ("bottom" | "top" | "left" | "right")
        const pDt = worldToSvg(0.5 * (x1 + x2), 0.5 * (y1 + y2));
        const pSt = worldToSvg(0.5 * (sx0 + sx1), 0.5 * (sy0 + sy1));
        const pA = worldToSvg(x1, y1), pB = worldToSvg(x2, y2);
        const dtSvgHoriz = Math.abs(pB.y - pA.y) <= Math.abs(pB.x - pA.x);
        const dtEdge = dtSvgHoriz
          ? (pSt.y < pDt.y ? "bottom" : "top")
          : (pSt.x < pDt.x ? "right" : "left");
        return { rect: [sx0, sy0, sx1, sy1], dtEdge, dtBm };
      }

      const bay = (state.bays || []).find(b => b.bay_ix === swObj.bay_ix && b.bay_iy === swObj.bay_iy) || (state.bays || [])[0];
      if (!bay) return null;
      const wb = Math.min(w, bay.x1_m - bay.x0_m), lb = Math.min(l, bay.y1_m - bay.y0_m);
      let rect;
      if (dtAnc === "Phải") rect = [bay.x1_m - wb, bay.y0_m, bay.x1_m, bay.y0_m + lb];
      else if (dtAnc === "Giữa") { const mx = 0.5 * (bay.x0_m + bay.x1_m); rect = [mx - 0.5 * wb, bay.y0_m, mx + 0.5 * wb, bay.y0_m + lb]; }
      else rect = [bay.x0_m, bay.y0_m, bay.x0_m + wb, bay.y0_m + lb];
      const horizStepsDef = (swObj.span_direction === "Y") ? (!state.landscape) : state.landscape;
      const dtEdge = horizStepsDef ? (extSide >= 0 ? "bottom" : "top") : (extSide >= 0 ? "left" : "right");
      return { rect, dtEdge, dtBm: null };
    }

    // Vẽ chi tiết ô Cầu thang bộ theo hệ trục cục bộ (u, v): v = 0 LUÔN LÀ MÉP DẦM CHIẾU TỚI (DT)
    const sw = state.stair;
    if (sw && sw.enabled) {
      const comp = computeStairRectJS(sw);
      if (comp && comp.rect) {
        const [sx0, sy0, sx1, sy1] = comp.rect;
        const dtEdge = comp.dtEdge || "bottom";
        sw.rect = [sx0, sy0, sx1, sy1];
        const p0 = worldToSvg(sx0, sy0), p1 = worldToSvg(sx1, sy1);
        const rx = Math.min(p0.x, p1.x), ry = Math.min(p0.y, p1.y);
        const rw = Math.abs(p1.x - p0.x), rh = Math.abs(p1.y - p0.y);
        const isSel = (state.selectedKind === "stair");
        const stc = String(sw.stair_type_code || "2_ve_chu_U");
        const stStroke = isSel ? "#38bdf8" : "#f59e0b";
        const stSw = isSel ? 2.5 : 1.7;
        const stFill = "rgba(245,158,11,0.22)";
        const cnFill = "rgba(251,191,36,0.13)";
        const showDcn = !["1_ve_thang", "thang_tron", "thang_xoan_oc"].includes(stc) && (sw.has_landing_beam !== false);
        const mirror = Boolean(sw.mirror_flip);
        const nTot = Math.max(12, Number(sw.num_steps || 21));

        // Ánh xạ tọa độ cục bộ (u: dọc DT [0..U], v: vuông góc ra xa mép DT [0..V]) sang SVG (x, y)
        const isDtHorizSvg = (dtEdge === "bottom" || dtEdge === "top");
        const U = isDtHorizSvg ? rw : rh;
        const V = isDtHorizSvg ? rh : rw;
        const uvToSvg = (u, v) => {
          const uEff = mirror ? (U - u) : u;
          if (dtEdge === "bottom") return { x: rx + uEff, y: ry + rh - v };
          if (dtEdge === "top") return { x: rx + uEff, y: ry + v };
          if (dtEdge === "right") return { x: rx + rw - v, y: ry + uEff };
          return { x: rx + v, y: ry + uEff };
        };
        const uvLine = (u1, v1, u2, v2, stroke, width, extra) => {
          const a = uvToSvg(u1, v1), b = uvToSvg(u2, v2);
          return `<line x1="${a.x.toFixed(1)}" y1="${a.y.toFixed(1)}" x2="${b.x.toFixed(1)}" y2="${b.y.toFixed(1)}" stroke="${stroke}" stroke-width="${width}" ${extra || ""}/>`;
        };
        const uvRect = (u0, v0, u1, v1, fill, stroke, width, extra) => {
          const a = uvToSvg(u0, v0), b = uvToSvg(u1, v1);
          const x = Math.min(a.x, b.x), y = Math.min(a.y, b.y);
          return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${Math.abs(b.x - a.x).toFixed(1)}" height="${Math.abs(b.y - a.y).toFixed(1)}" fill="${fill}" stroke="${stroke}" stroke-width="${width}" ${extra || ""}/>`;
        };
        const uvPoly = (ptsUv, fill, stroke, width) => {
          const s = ptsUv.map(([u, v]) => { const p = uvToSvg(u, v); return `${p.x.toFixed(1)},${p.y.toFixed(1)}`; }).join(" ");
          return `<polygon points="${s}" fill="${fill}" stroke="${stroke}" stroke-width="${width}"/>`;
        };
        const uvSteps = (u0, v0, u1, v1, alongV, cnt) => {
          let s = "";
          const n = Math.max(3, Math.min(18, cnt));
          for (let i = 1; i < n; i++) {
            const t = i / n;
            if (alongV) {
              const vv = v0 + (v1 - v0) * t;
              s += uvLine(u0 + 1.2, vv, u1 - 1.2, vv, "#fbbf24", 1, 'stroke-opacity="0.68"');
            } else {
              const uu = u0 + (u1 - u0) * t;
              s += uvLine(uu, v0 + 1.2, uu, v1 - 1.2, "#fbbf24", 1, 'stroke-opacity="0.68"');
            }
          }
          return s;
        };
        const uvArrow = (u1, v1, u2, v2) => {
          const a = uvToSvg(u1, v1), b = uvToSvg(u2, v2);
          const ang = Math.atan2(b.y - a.y, b.x - a.x), al = 7;
          const ax1 = b.x - al * Math.cos(ang - 0.45), ay1 = b.y - al * Math.sin(ang - 0.45);
          const ax2 = b.x - al * Math.cos(ang + 0.45), ay2 = b.y - al * Math.sin(ang + 0.45);
          return `<line x1="${a.x.toFixed(1)}" y1="${a.y.toFixed(1)}" x2="${b.x.toFixed(1)}" y2="${b.y.toFixed(1)}" stroke="#38bdf8" stroke-width="1.65"/>` +
            `<polyline points="${ax1.toFixed(1)},${ay1.toFixed(1)} ${b.x.toFixed(1)},${b.y.toFixed(1)} ${ax2.toFixed(1)},${ay2.toFixed(1)}" fill="none" stroke="#38bdf8" stroke-width="1.65"/>`;
        };
        const uvWinder = (uc, vc, uo, vo, kW) => {
          let s = uvLine(uc, vc, uo, vo, "#fbbf24", 1.15, 'stroke-opacity="0.88"');
          if (kW >= 3) {
            s += uvLine(uc, vc, uo, vc + (vo - vc) * 0.52, "#fbbf24", 1, 'stroke-opacity="0.72"');
            s += uvLine(uc, vc, uc + (uo - uc) * 0.52, vo, "#fbbf24", 1, 'stroke-opacity="0.72"');
          }
          return s;
        };

        let bodySvg = "";
        let shortTag = "2V-U";
        const pxPerM = state.PX_M || 64.0;
        const fwPxRaw = Math.max(18, Number(sw.flight_width_m || 1.1) * pxPerM);
        const lwPxRaw = Math.max(18, Number(sw.landing_width_m || 1.1) * pxPerM);

        if (stc === "1_ve_thang") {
          shortTag = "1V-I";
          bodySvg += uvRect(0, 0, U, V, stFill, stStroke, stSw);
          bodySvg += uvSteps(0, 0, U, V, true, Math.min(18, nTot - 1));
          // Mũi tên đi từ chân thang (v = V) thẳng vào mép dầm DT (v = 0)
          bodySvg += uvArrow(U * 0.5, V - 7, U * 0.5, 6);
        } else if (stc === "2_ve_chu_L") {
          shortTag = "2V-L";
          // Vế 1 đi ngang phía xa DT (u: U -> fU), tới chiếu nghỉ góc [0..fU, V-fV..V], rồi Vế 2 đi thẳng vào mép DT (v: V-fV -> 0)
          const fU = Math.max(18, Math.min(fwPxRaw, U * 0.45));
          const fV = Math.max(18, Math.min(lwPxRaw, V * 0.45));
          const nF1 = Math.max(4, Math.min(14, Number(sw.flight1_steps || Math.round(nTot * 0.5))));
          const nF2 = Math.max(4, Math.min(14, nTot - nF1));
          bodySvg += uvPoly([[0, 0], [fU, 0], [fU, V - fV], [U, V - fV], [U, V], [0, V]], stFill, stStroke, stSw);
          bodySvg += uvRect(0, V - fV, fU, V, cnFill, "#f59e0b", 1.2);
          bodySvg += uvSteps(fU, V - fV, U, V, false, nF1);
          bodySvg += uvSteps(0, 0, fU, V - fV, true, nF2);
          bodySvg += uvArrow(U - 7, V - fV * 0.5, fU * 0.5, V - fV * 0.5);
          bodySvg += uvArrow(fU * 0.5, V - fV * 0.5, fU * 0.5, 6);
          if (showDcn) bodySvg += uvLine(0, V - fV, fU, V - fV, "#38bdf8", 2.2, 'stroke-dasharray="5 3"');
        } else if (["3_ve_chu_U", "3_ve_chu_U_2cn_chia_bac", "3_ve_chu_U_1cn_chia_bac"].includes(stc)) {
          shortTag = stc === "3_ve_chu_U" ? "3V-U" : (stc === "3_ve_chu_U_2cn_chia_bac" ? "3V-2CN" : "3V-1CN");
          const kW = Number(sw.winder_steps_per_landing || 2);
          const wPos = String(sw.winder_landing_pos || "Dưới");
          const wCN1 = (stc === "3_ve_chu_U_2cn_chia_bac") || (stc === "3_ve_chu_U_1cn_chia_bac" && wPos !== "Trên");
          const wCN2 = (stc === "3_ve_chu_U_2cn_chia_bac") || (stc === "3_ve_chu_U_1cn_chia_bac" && wPos === "Trên");
          const nMid = Math.max(2, Number(sw.middle_flight_steps || 3));
          const nSide = Math.max(4, Math.floor((nTot - nMid) / 2));
          const fU = Math.max(16, Math.min(fwPxRaw, U * 0.32));
          const lV = Math.max(18, Math.min(lwPxRaw, V * 0.36));

          // Vế 1 (u: 0..fU), CN1, Vế giữa (v: V-lV..V), CN2, Vế 3 (u: U-fU..U đi thẳng vào DT tại v=0)
          bodySvg += uvPoly(
            [[0, 0], [fU, 0], [fU, V - lV], [U - fU, V - lV], [U - fU, 0], [U, 0], [U, V], [0, V]],
            stFill, stStroke, stSw
          );
          bodySvg += uvRect(0, V - lV, fU, V, cnFill, "#f59e0b", 1.15);
          bodySvg += uvRect(U - fU, V - lV, U, V, cnFill, "#f59e0b", 1.15);
          bodySvg += uvSteps(0, 0, fU, V - lV, true, nSide);
          bodySvg += uvSteps(fU, V - lV, U - fU, V, false, nMid + 1);
          bodySvg += uvSteps(U - fU, 0, U, V - lV, true, nSide);
          if (wCN1) bodySvg += uvWinder(fU, V - lV, 0, V, kW);
          if (wCN2) bodySvg += uvWinder(U - fU, V - lV, U, V, kW);
          // Chỉ kẻ 3 cạnh bên trong của lõi rỗng (không vẽ cạnh v=0 đè lên dầm DT)
          bodySvg += uvLine(fU, 0, fU, V - lV, "#94a3b8", 1.0, 'stroke-dasharray="3 3"');
          bodySvg += uvLine(fU, V - lV, U - fU, V - lV, "#94a3b8", 1.0, 'stroke-dasharray="3 3"');
          bodySvg += uvLine(U - fU, V - lV, U - fU, 0, "#94a3b8", 1.0, 'stroke-dasharray="3 3"');
          // Mũi tên 3 vế: Vế 1 (từ v=0 ra xa DT) -> Vế giữa -> Vế 3 (về thẳng mép DT tại v=0)
          bodySvg += uvArrow(fU * 0.5, 6, fU * 0.5, V - lV * 0.5);
          bodySvg += uvArrow(fU * 0.5, V - lV * 0.5, U - fU * 0.5, V - lV * 0.5);
          bodySvg += uvArrow(U - fU * 0.5, V - lV * 0.5, U - fU * 0.5, 6);
          if (showDcn) bodySvg += uvLine(2, V - lV, U - 2, V - lV, "#38bdf8", 2.1, 'stroke-dasharray="5 3"');
        } else if (stc === "thang_tron" || stc === "thang_xoan_oc") {
          const isSp = (stc === "thang_xoan_oc");
          shortTag = isSp ? "XOẮN ỐC" : "TRÒN";
          const rOut = Math.max(20, Math.min(U, V) * 0.48);
          const rIn = isSp ? Math.max(7, rOut * 0.19) : Math.max(12, rOut * 0.40);
          const uc = U * 0.5, vc = V * 0.5;
          const sweepRad = ((isSp ? 315 : 240) * Math.PI) / 180.0;
          // Điểm kết thúc (chiếu tới) nằm tại góc -pi/2 trong (u,v) => v = vc - rOut (hướng về mép DT v = 0)
          const aEnd = -Math.PI * 0.5;
          const aStart = aEnd - sweepRad;
          const nArc = 32;
          const outerPts = [], innerPts = [];
          for (let i = 0; i <= nArc; i++) {
            const ang = aStart + (sweepRad * i) / nArc;
            outerPts.push(uvToSvg(uc + rOut * Math.cos(ang), vc + rOut * Math.sin(ang)));
            innerPts.push(uvToSvg(uc + rIn * Math.cos(ang), vc + rIn * Math.sin(ang)));
          }
          const dParts = [`M ${outerPts[0].x.toFixed(1)} ${outerPts[0].y.toFixed(1)}`];
          for (let i = 1; i <= nArc; i++) dParts.push(`L ${outerPts[i].x.toFixed(1)} ${outerPts[i].y.toFixed(1)}`);
          for (let i = nArc; i >= 0; i--) dParts.push(`L ${innerPts[i].x.toFixed(1)} ${innerPts[i].y.toFixed(1)}`);
          dParts.push("Z");
          bodySvg += uvRect(0, 0, U, V, "none", "rgba(245,158,11,0.26)", 0.9, 'stroke-dasharray="3 3"');
          bodySvg += `<path d="${dParts.join(" ")}" fill="${stFill}" stroke="${stStroke}" stroke-width="${stSw}"/>`;
          const nRad = Math.max(12, Math.min(24, nTot));
          for (let i = 1; i < nRad; i++) {
            const ang = aStart + (sweepRad * i) / nRad;
            bodySvg += uvLine(uc + rIn * Math.cos(ang), vc + rIn * Math.sin(ang), uc + rOut * Math.cos(ang), vc + rOut * Math.sin(ang), "#fbbf24", 1, 'stroke-opacity="0.72"');
          }
          const rWalk = 0.5 * (rIn + rOut);
          const wPts = [];
          for (let i = 2; i <= nArc - 2; i++) {
            const ang = aStart + (sweepRad * i) / nArc;
            const wp = uvToSvg(uc + rWalk * Math.cos(ang), vc + rWalk * Math.sin(ang));
            wPts.push(`${wp.x.toFixed(1)},${wp.y.toFixed(1)}`);
          }
          bodySvg += `<polyline points="${wPts.join(" ")}" fill="none" stroke="#38bdf8" stroke-width="1.6" stroke-dasharray="4 2"/>`;
          const cSvg = uvToSvg(uc, vc);
          if (isSp) {
            bodySvg += `<circle cx="${cSvg.x.toFixed(1)}" cy="${cSvg.y.toFixed(1)}" r="${rIn.toFixed(1)}" fill="#ec4899" fill-opacity="0.68" stroke="#fbcfe8" stroke-width="1.8"/>`;
          } else {
            bodySvg += `<circle cx="${cSvg.x.toFixed(1)}" cy="${cSvg.y.toFixed(1)}" r="${rIn.toFixed(1)}" fill="rgba(15,23,42,0.55)" stroke="#f59e0b" stroke-width="1.1" stroke-dasharray="3 3"/>`;
          }
        } else {
          shortTag = stc === "ban_gap_khuc" ? "ZICZAC" : "2V-U";
          const nHalf = Math.max(5, Math.ceil(nTot / 2));
          const lV = Math.max(16, Math.min(lwPxRaw, V * 0.34));
          const gU = Math.max(4, U * 0.06);
          const fU = (U - gU) * 0.5;
          bodySvg += uvRect(0, V - lV, U, V, cnFill, stStroke, stSw);
          bodySvg += uvRect(0, 0, fU, V - lV, stFill, stStroke, stSw);
          bodySvg += uvRect(fU + gU, 0, U, V - lV, stFill, stStroke, stSw);
          bodySvg += uvSteps(0, 0, fU, V - lV, true, nHalf);
          bodySvg += uvSteps(fU + gU, 0, U, V - lV, true, nHalf);
          bodySvg += uvArrow(fU * 0.5, 6, fU * 0.5, V - lV * 0.5);
          bodySvg += uvArrow(fU + gU + fU * 0.5, V - lV * 0.5, fU + gU + fU * 0.5, 6);
          if (showDcn) bodySvg += uvLine(2, V - lV, U - 2, V - lV, "#38bdf8", 2.1, 'stroke-dasharray="5 3"');
        }

        const badgeTxt = `${shortTag} • ${sw.num_steps}b (${sw.waist_mm}mm)`;
        const badgeW = Math.max(96, badgeTxt.length * 5.2 + 12);
        parts.push(`<g class="stair-obj-node" style="cursor:pointer;">
          ${bodySvg}
          <rect x="${rx + rw * 0.5 - badgeW * 0.5}" y="${ry + rh * 0.5 - 10}" width="${badgeW}" height="20" rx="4" fill="${pillBg}" stroke="#f59e0b" stroke-width="1"/>
          <text x="${rx + rw * 0.5}" y="${ry + rh * 0.5 + 3}" text-anchor="middle" fill="#fbbf24" font-size="8.2" font-weight="800">${badgeTxt}</text>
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
      const ovWarn = state.wallOverlapWarning || null;
      const ovWarnHtml = ovWarn
        ? `<div class="ins-warn">
             <b>⚠️ CẢNH BÁO VẼ TRÙNG LẬP TƯỜNG:</b> ${ovWarn.message}
             <div class="ins-row" style="margin-top:5px;">
               <button class="btn active" id="btnForceWallOverwrite" ${dis}>🔄 Ghi đè tường cũ</button>
               <button class="btn" id="btnDismissWallWarn">✖ Bỏ qua</button>
             </div>
           </div>`
        : "";
      const bindWallWarnBtns = () => {
        const bDis = document.getElementById("btnDismissWallWarn");
        if (bDis) bDis.onclick = () => { state.wallOverlapWarning = null; helpers.renderAll(); };
        const bOvr = document.getElementById("btnForceWallOverwrite");
        if (bOvr && ovWarn && !state.locked) {
          bOvr.onclick = () => {
            helpers.pushUndo();
            if (ovWarn.kind === "beam_overlap" && Array.isArray(ovWarn.beamTargets)) {
              ovWarn.beamTargets.forEach(item => {
                const w = (state.walls || []).find(it => it.segment_id === item.segment_id);
                if (!w) return;
                w.thickness_mm = ovWarn.thickness_mm;
                w.brick_type = ovWarn.brick_type;
                w.opening_ratio = ovWarn.opening_ratio;
                w.align_mode = item.align_mode;
                w.height_mode = ovWarn.height_mode;
                w.custom_height_m = ovWarn.custom_height_m;
              });
              const lastT = ovWarn.beamTargets[ovWarn.beamTargets.length - 1];
              if (lastT) { state.selectedKind = "wall"; state.selectedId = lastT.segment_id; }
            } else if (ovWarn.kind === "pwall_overlap" && ovWarn.pendingPwall) {
              const dropIds = new Set(ovWarn.conflictIds || []);
              state.partitionWalls = (state.partitionWalls || []).filter(pw => !dropIds.has(pw.wall_id));
              state.partitionWalls.push(ovWarn.pendingPwall);
              state.selectedKind = "pwall"; state.selectedId = ovWarn.pendingPwall.wall_id;
            }
            state.wallOverlapWarning = null;
            state.dirty = true;
            helpers.renderAll();
          };
        }
      };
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
            ${ovWarnHtml}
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
          bindWallWarnBtns();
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
            ${ovWarnHtml}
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
          bindWallWarnBtns();
          return true;
        }
      }
      const preset = getSelectedWallPreset(state);
      const demoH = (state.wallHeightMode === "custom") ? Number(state.wallCustomH || 2.8) : Number(state.defaultPartH || 3.0);
      const demoLd = calcWallLoadJS(state, demoH, preset.thickness_mm, preset.brick_type, preset.default_opening || 0);
      inspector.innerHTML = `
        <div class="ins-title">🧱 Công cụ Vẽ Tường — ${state.storyLabel}</div>
        ${ovWarnHtml}
        <div class="ins-ok">Mẫu đang chọn: <b>${preset.label}</b><br>Tải quy đổi (H=${demoH}m): g_tc=<b>${demoLd.gk}</b> • g_tt=<b>${demoLd.gd} kN/m</b></div>
        <div class="ins-empty">
          • <b>🧱 Vẽ tường:</b> chọn chế độ <b>Vẽ tim / Biên trái / Biên phải</b> (nhấn <b>Space</b> để đảo bên kiểu Revit), chọn <b>Loại tường</b> &amp; <b>Chiều cao</b> (Mặc định / Tùy chọn), click 2 điểm để vẽ lên dầm hoặc chia phòng trên sàn.<br><br>
          • <b>🗑️ Xóa tường:</b> chọn đoạn tường rồi bấm <b>🗑️ Xóa tường</b> (hoặc phím <b>Delete</b>), hoặc bật chế độ tẩy để click xóa nhanh.<br><br>
          • Nhấn <b>🔒 Chốt bản vẽ</b> để xuất <b>Bảng Tải trọng Tường</b> và đưa vào tính nội lực.
        </div>
      `;
      bindWallWarnBtns();
      return true;
    }

    if (state.mode === "stairs") {
      const sw = state.stair || {};
      const ev = state.elevator || {};
      const dtList = state.dtBeams || [];
      const ctList = state.ctBeams || [];
      const sbStat = state.stairBeamStatus || {};
      const isEvTab = (state.selectedKind === "elevator");
      const stOpts = Object.entries(state.stairTypeOptions || {}).map(([k, v]) => `<option value="${k}" ${k === sw.stair_type_code ? "selected" : ""}>${v}</option>`).join("");
      const curDtObj = dtList.find(b => String(b.beam_id) === String(sw.landing_dt_beam_id || "")) || null;
      let sidePosLbl = "⬇️ Phía dưới dầm DT", sideNegLbl = "⬆️ Phía trên dầm DT";
      let ancLblMap = { "Trái": "Trái (đầu DT)", "Giữa": "Giữa DT", "Phải": "Phải (cuối DT)" };
      let dtTightNote = "";
      if (curDtObj) {
        const dxD = Number(curDtObj.x2_m) - Number(curDtObj.x1_m), dyD = Number(curDtObj.y2_m) - Number(curDtObj.y1_m);
        const isWH = Math.abs(dyD) <= Math.abs(dxD);
        const dtLenM = Math.hypot(dxD, dyD);
        const spanAlongDt = isWH ? Number(sw.width_m || 2.4) : Number(sw.length_m || 4.0);
        if (spanAlongDt >= dtLenM - 0.05) {
          dtTightNote = `<div style="font-size:10px;color:#fbbf24;padding:3px 6px;border-radius:4px;background:rgba(245,158,11,0.12);border:1px dashed rgba(245,158,11,0.45);">ℹ️ Chiều ${isWH ? "Rộng X" : "Dài Y"} (${spanAlongDt.toFixed(1)}m) ≥ chiều dài DT (${dtLenM.toFixed(1)}m): giảm kích thước hoặc dùng <b>Lệch dọc DT</b> để dịch vị trí.</div>`;
        }
        // Ánh xạ đúng hướng màn hình (landscape / portrait) cho +1 / -1
        const isDtSvgHoriz = isWH ? (!state.landscape) : Boolean(state.landscape);
        if (isDtSvgHoriz) {
          if (state.landscape) { sidePosLbl = "⬇️ Phía dưới dầm DT"; sideNegLbl = "⬆️ Phía trên dầm DT"; }
          else { sidePosLbl = "⬆️ Phía trên dầm DT"; sideNegLbl = "⬇️ Phía dưới dầm DT"; }
          ancLblMap = { "Trái": "⬅️ Đầu trái DT", "Giữa": "⏺️ Giữa DT", "Phải": "➡️ Đầu phải DT" };
        } else {
          if (state.landscape) { sidePosLbl = "➡️ Phía phải dầm DT"; sideNegLbl = "⬅️ Phía trái dầm DT"; }
          else { sidePosLbl = "➡️ Phía phải dầm DT"; sideNegLbl = "⬅️ Phía trái dầm DT"; }
          ancLblMap = { "Trái": "⬇️ Đầu dưới DT", "Giữa": "⏺️ Giữa DT", "Phải": "⬆️ Đầu trên DT" };
        }
      }
      const dtAncVal = String(sw.dt_anchor || "Giữa");
      const dtAncOpts = ["Trái", "Giữa", "Phải"].map(a => `<option value="${a}" ${a === dtAncVal ? "selected" : ""}>${ancLblMap[a] || a}</option>`).join("");
      const dtBeamOpts = dtList.length
        ? dtList.map(b => `<option value="${b.beam_id}" ${String(b.beam_id) === String(sw.landing_dt_beam_id || "") ? "selected" : ""}>${b.label} (${b.story_name || ""})</option>`).join("")
        : `<option value="">⚠️ Chưa có Dầm chiếu tới (DT)</option>`;
      const ctBeamOpts = ctList.length
        ? ctList.map(b => `<option value="${b.beam_id}" ${String(b.beam_id) === String(sw.foot_ct_beam_id || "") ? "selected" : ""}>${b.label} (${b.story_name || ""})</option>`).join("")
        : `<option value="">⚠️ Chưa có Dầm chân thang (CT)</option>`;
      const storyNames = (state.storyNames && state.storyNames.length) ? state.storyNames : ["Tầng 1", "Tầng 2", "Tầng 3"];
      const s0Opts = storyNames.map((nm, i) => `<option value="${i}" ${i === Number(sw.start_story_index || 0) ? "selected" : ""}>${nm}</option>`).join("");
      const s1Opts = storyNames.map((nm, i) => `<option value="${i}" ${i === Number(sw.end_story_index != null ? sw.end_story_index : storyNames.length - 1) ? "selected" : ""}>${nm}</option>`).join("");
      const isNoDcnType = ["1_ve_thang", "thang_tron", "thang_xoan_oc"].includes(sw.stair_type_code);
      const hasDcn = (!isNoDcnType) && (sw.has_landing_beam !== false);
      const dcnHOpts = [250, 300, 350, 400].map(v => `<option value="${v}" ${v === Number(sw.landing_beam_h_mm || 300) ? "selected" : ""}>${v} mm</option>`).join("");
      const stZBot = Number(metaA.z_bot_m != null ? metaA.z_bot_m : 0.0);
      const stZTop = Number(metaA.z_top_m != null ? metaA.z_top_m : Number(state.storyHeightM || 3.3));
      const stH = Number(metaA.story_h_m != null ? metaA.story_h_m : Math.max(2.0, stZTop - stZBot));
      const stZMid = Number(metaA.z_landing_m != null ? metaA.z_landing_m : (0.5 * (stZBot + stZTop)));
      const stBotLbl = String(metaA.bot_label || "Sàn tầng dưới");
      const stTopLbl = String(metaA.top_label || "Sàn tầng trên");
      const riserMm = (stH * 1000.0) / Math.max(1, Number(sw.num_steps || 21));
      const strideMm = 2.0 * riserMm + Number(sw.tread_mm || 260);
      const stepOk = (riserMm >= 135 && riserMm <= 195 && strideMm >= 550 && strideMm <= 680);
      const zPit = Number(metaA.z_pit_m != null ? metaA.z_pit_m : -(Number(ev.pit_depth_m || 1.4)));
      const zShaftTop = Number(metaA.z_shaft_top_m != null ? metaA.z_shaft_top_m : Number(metaA.total_height_m || stZTop));
      const dtWarnBox = (sbStat.missing_dt || sbStat.missing_ct)
        ? `<div class="ins-warn planted">⚠️ <b>Thiếu dầm gối thang:</b> ${sbStat.missing_dt ? "Chưa có <b>Dầm chiếu tới (DT)</b>" : ""}${sbStat.missing_dt && sbStat.missing_ct ? " &amp; " : ""}${sbStat.missing_ct ? "Chưa có <b>Dầm chân thang (CT)</b>" : ""}. Quay về <b>Tab Dầm</b> gõ lệnh <b>DT</b>/<b>CT</b> để vẽ hoặc gán dầm có sẵn.</div>`
        : "";

      const stFemCard = isEvTab
        ? `<div class="${ev.enabled ? "ins-ok" : "ins-warn info"}">
             <b>${ev.enabled ? "✅ Mô hình Giếng Thang máy FEM" : "ℹ️ Thang máy đang TẮT"}:</b> Hố thang ${ev.shaft_w_m || 1.6}×${ev.shaft_l_m || 1.6} m (tải ${ev.capacity_kg || 450} kg, ${ev.shaft_type === "vach_btct" ? "vách BTCT liền khối" : "khung cột + dầm giằng"}).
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
             <b>${!sw.enabled ? "ℹ️ Cầu thang đang TẮT" : (stepOk ? "✅ Mô hình Cầu thang FEM" : "⚠️ Kiểm tra kích thước bậc thang")}:</b> ${sw.num_steps || 21} bậc (h=${Math.round(riserMm)}mm, 2h+b=${Math.round(strideMm)}mm).
             <div style="margin-top:5px;padding-top:4px;border-top:1px dashed var(--border);font-size:10.2px;line-height:1.4;">
               <div style="font-weight:700;margin-bottom:2px;">⚙️ Mô hình nội lực 2D / 3D:</div>
               <div>• Tự động <b>trừ diện tích lỗ mở thang</b> theo hình bao thực tế khỏi ô sàn (không chiếm trọn ô lưới).</div>
               <div>• Truyền trực tiếp phản lực gối đỉnh lên <b>Dầm chiếu tới (DT)</b>, gối chân lên <b>Dầm chân thang (CT)</b>${hasDcn ? " và gối giữa tầng lên <b>Dầm chiếu nghỉ (DCN)</b>" : " (<b>không DCN</b> — bản thang gãy khúc tự mang)"} vào FEM 2D/3D.</div>
             </div>
           </div>
           <div style="font-size:10.6px;padding:6px 8px;border:1px solid var(--border);border-radius:6px;background:rgba(56,189,248,0.06);line-height:1.45;">
             <div style="font-weight:700;color:var(--accent);margin-bottom:2px;">📏 Ràng buộc cao độ cầu thang</div>
             <div>Sàn xuất phát (CT): <b>${stBotLbl}</b> (<b>${fmtCosA(stZBot)}</b>)</div>
             <div>Chiếu nghỉ: <b>${fmtCosA(stZMid)}</b> (${hasDcn ? `Có DCN 200×${sw.landing_beam_h_mm || 300}mm` : "Không dùng DCN"})</div>
             <div>Sàn đích (DT): <b>${stTopLbl}</b> (<b>${fmtCosA(stZTop)}</b>) • <b>H = ${stH.toFixed(2)} m</b></div>
           </div>`;

      const tabBarHtml = `<div style="display:flex;gap:5px;margin-bottom:6px;">
        <button class="btn ${!isEvTab ? "active" : ""}" id="btnInsTabStair" style="flex:1;justify-content:center;">🪜 Cầu thang (${sw.enabled ? "Bật" : "Tắt"})</button>
        <button class="btn ${isEvTab ? "active" : ""}" id="btnInsTabElev" style="flex:1;justify-content:center;">🛗 Thang máy (${ev.enabled ? "Bật" : "Tắt"})</button>
      </div>`;

      const isLType = (sw.stair_type_code === "2_ve_chu_L");
      const isU3Type = ["3_ve_chu_U", "3_ve_chu_U_2cn_chia_bac", "3_ve_chu_U_1cn_chia_bac"].includes(sw.stair_type_code);
      const isWinderType = ["3_ve_chu_U_2cn_chia_bac", "3_ve_chu_U_1cn_chia_bac"].includes(sw.stair_type_code);
      const extraStepHtml = isLType
        ? `<label class="ins-field">Số bậc Vế 1 (chữ L)<input id="insSwF1" type="number" min="4" max="24" step="1" value="${sw.flight1_steps || 12}" ${dis}/></label>`
        : (isU3Type
          ? `<div class="ins-row">
               <label class="ins-field">Bậc Vế giữa (3 vế)<input id="insSwMid" type="number" min="2" max="8" step="1" value="${sw.middle_flight_steps || 3}" ${dis}/></label>
               ${isWinderType ? `<label class="ins-field">Bậc chéo/CN<select id="insSwWSteps" ${dis}><option value="2" ${Number(sw.winder_steps_per_landing || 2) === 2 ? "selected" : ""}>2 bậc</option><option value="3" ${Number(sw.winder_steps_per_landing || 2) === 3 ? "selected" : ""}>3 bậc</option></select></label>` : `<div></div>`}
             </div>
             ${sw.stair_type_code === "3_ve_chu_U_1cn_chia_bac" ? `<label class="ins-field">CN chia bậc đặt ở<select id="insSwWPos" ${dis}><option value="Dưới" ${sw.winder_landing_pos !== "Trên" ? "selected" : ""}>Dưới (Vế 1–2)</option><option value="Trên" ${sw.winder_landing_pos === "Trên" ? "selected" : ""}>Trên (Vế 2–3)</option></select></label>` : ""}`
          : "");

      const capOpts = [300, 350, 450, 630].map(v => `<option value="${v}" ${v === Number(ev.capacity_kg || 450) ? "selected" : ""}>${v} kg</option>`).join("");
      const pitWOpts = [150, 200, 250].map(v => `<option value="${v}" ${v === Number(ev.pit_wall_mm || 200) ? "selected" : ""}>${v} mm</option>`).join("");
      const pitSOpts = [200, 250, 300].map(v => `<option value="${v}" ${v === Number(ev.pit_slab_mm || 250) ? "selected" : ""}>${v} mm</option>`).join("");
      const ohHOpts = [300, 350, 400, 450].map(v => `<option value="${v}" ${v === Number(ev.overhead_beam_h_mm || 350) ? "selected" : ""}>${v} mm</option>`).join("");
      const evBayOpts = (state.bays || []).map(b => `<option value="${b.bay_ix}-${b.bay_iy}" ${(b.bay_ix === ev.bay_ix && b.bay_iy === ev.bay_iy) ? "selected" : ""}>Ô ${b.label}</option>`).join("");
      const evAncOpts = ["Giữa ô", "Trái", "Phải", "Trước", "Sau"].map(a => `<option value="${a}" ${a === (ev.anchor || "Giữa ô") ? "selected" : ""}>${a}</option>`).join("");

      const bodyHtml = isEvTab
        ? `<label class="ins-field"><input id="insEvEn" type="checkbox" ${ev.enabled ? "checked" : ""} ${dis}/> 🛗 Bật Thang máy gia đình (Hố pit + Giếng + Dầm đỉnh)</label>
           <div class="ins-row">
             <label class="ins-field">Tải trọng cabin<select id="insEvCap" ${dis || (!ev.enabled ? "disabled" : "")}>${capOpts}</select></label>
             <label class="ins-field">Kết cấu giếng<select id="insEvShType" ${dis || (!ev.enabled ? "disabled" : "")}><option value="khung_btct" ${ev.shaft_type !== "vach_btct" ? "selected" : ""}>Khung cột + dầm</option><option value="vach_btct" ${ev.shaft_type === "vach_btct" ? "selected" : ""}>Vách BTCT liền khối</option></select></label>
           </div>
           <label class="ins-field"><input id="insEvU3" type="checkbox" ${(ev.inside_stair_u3 && sw.enabled) ? "checked" : ""} ${dis || (!ev.enabled || !sw.enabled ? "disabled" : "")}/> 🎯 Lồng tâm cầu thang bộ (tự căn giữa lòng thang)</label>
           <div class="ins-row">
             <label class="ins-field">Rộng giếng X (m)<input id="insEvW" type="number" step="0.05" min="1.0" max="2.8" value="${ev.shaft_w_m || 1.6}" ${dis || (!ev.enabled ? "disabled" : "")}/></label>
             <label class="ins-field">Dài giếng Y (m)<input id="insEvL" type="number" step="0.05" min="1.0" max="2.8" value="${ev.shaft_l_m || 1.6}" ${dis || (!ev.enabled ? "disabled" : "")}/></label>
           </div>
           <div class="ins-row">
             <label class="ins-field">Sâu hố pit (m)<input id="insEvPitD" type="number" step="0.1" min="0.6" max="2.0" value="${ev.pit_depth_m || 1.4}" ${dis || (!ev.enabled ? "disabled" : "")}/></label>
             <label class="ins-field">Cao dầm đỉnh<select id="insEvOhH" ${dis || (!ev.enabled ? "disabled" : "")}>${ohHOpts}</select></label>
           </div>
           <div class="ins-row">
             <label class="ins-field">Dày vách pit<select id="insEvPitW" ${dis || (!ev.enabled ? "disabled" : "")}>${pitWOpts}</select></label>
             <label class="ins-field">Dày đáy pit<select id="insEvPitS" ${dis || (!ev.enabled ? "disabled" : "")}>${pitSOpts}</select></label>
           </div>
           ${!(ev.inside_stair_u3 && sw.enabled) ? `<div class="ins-row"><label class="ins-field">Ô đặt giếng<select id="insEvBay" ${dis || (!ev.enabled ? "disabled" : "")}>${evBayOpts}</select></label><label class="ins-field">Neo giếng<select id="insEvAnc" ${dis || (!ev.enabled ? "disabled" : "")}>${evAncOpts}</select></label></div>` : ""}`
        : `<label class="ins-field"><input id="insSwEn" type="checkbox" ${sw.enabled ? "checked" : ""} ${dis}/> 🪜 Bật Cầu thang bộ đồng bộ toàn công trình</label>
           <label class="ins-field">Dạng cầu thang<select id="insSwType" ${dis}>${stOpts}</select></label>
           <label class="ins-field">Dầm chiếu tới neo thang (DT)<select id="insSwDtId" ${dis}>${dtBeamOpts}</select></label>
           <div style="display:flex;gap:4px;flex-wrap:wrap;margin:2px 0 4px 0;">
             <button class="btn" id="btnQuickFlipDtSide" style="flex:1;justify-content:center;font-size:10.5px;" ${dis}>⇅ Đổi bên DT</button>
             <button class="btn" id="btnQuickMirrorStair" style="flex:1;justify-content:center;font-size:10.5px;" ${dis}>⇄ Đảo chiều lên</button>
           </div>
           <div class="ins-row">
             <label class="ins-field">Neo trên dầm DT<select id="insSwDtAnc" ${dis}>${dtAncOpts}</select></label>
             <label class="ins-field">Vị trí so với DT<select id="insSwDtSide" ${dis}><option value="-1" ${Number(sw.dt_extend_side || 1) < 0 ? "selected" : ""}>${sideNegLbl}</option><option value="1" ${Number(sw.dt_extend_side || 1) >= 0 ? "selected" : ""}>${sidePosLbl}</option></select></label>
           </div>
           ${dtTightNote}
           <div class="ins-row">
             <label class="ins-field">Lệch dọc DT (m)<input id="insSwDtOff" type="number" step="0.1" min="-6" max="6" value="${Number(sw.dt_offset_m || 0).toFixed(1)}" ${dis}/></label>
             <label class="ins-field" style="justify-content:flex-end;"><input id="insSwMirror" type="checkbox" ${sw.mirror_flip ? "checked" : ""} ${dis}/> Lật gương Trái↔Phải</label>
           </div>
           <label class="ins-field">Dầm chân thang dưới cùng (CT)<select id="insSwCtId" ${dis}>${ctBeamOpts}</select></label>
           <div class="ins-row">
             <label class="ins-field">Phương vế<select id="insSwDir" ${dis}><option value="Y" ${sw.span_direction === "Y" ? "selected" : ""}>Dọc Y</option><option value="X" ${sw.span_direction === "X" ? "selected" : ""}>Ngang X</option></select></label>
             <label class="ins-field">Rộng 1 vế (m)<input id="insSwFw" type="number" step="0.05" min="0.8" max="1.8" value="${sw.flight_width_m || 1.1}" ${dis}/></label>
           </div>
           <div class="ins-row">
             <label class="ins-field">Rộng bao X (m)<input id="insSwW" type="number" step="0.1" min="0.8" max="8" value="${sw.width_m || 2.4}" ${dis}/></label>
             <label class="ins-field">Dài bao Y (m)<input id="insSwL" type="number" step="0.1" min="0.8" max="8" value="${sw.length_m || 4.0}" ${dis}/></label>
           </div>
           <div class="ins-row">
             <label class="ins-field">Từ tầng<select id="insSwS0" ${dis}>${s0Opts}</select></label>
             <label class="ins-field">Đến tầng<select id="insSwS1" ${dis}>${s1Opts}</select></label>
           </div>
           <div class="ins-row">
             <label class="ins-field">Số bậc/tầng<input id="insSwSteps" type="number" step="1" min="13" max="31" value="${sw.num_steps || 21}" ${dis}/></label>
             <label class="ins-field">Mặt bậc (mm)<input id="insSwTread" type="number" step="10" min="220" max="320" value="${sw.tread_mm || 260}" ${dis}/></label>
           </div>
           <label class="ins-field">Dày bản thang (mm)<input id="insSwWaist" type="number" step="10" min="100" max="220" value="${sw.waist_mm || 130}" ${dis}/></label>
           <label class="ins-field"><input id="insSwHasDcn" type="checkbox" ${hasDcn ? "checked" : ""} ${dis || (isNoDcnType ? "disabled" : "")}/> Có Dầm chiếu nghỉ (DCN) — bỏ tích để tính bản thang không DCN</label>
           <div class="ins-row">
             <label class="ins-field">Chiếu nghỉ (m)<input id="insSwLw" type="number" step="0.05" min="0.9" max="2.2" value="${sw.landing_width_m || 1.1}" ${dis || (isNoDcnType ? "disabled" : "")}/></label>
             <label class="ins-field">Cao DCN<select id="insSwDcnH" ${dis || (!hasDcn ? "disabled" : "")}>${dcnHOpts}</select></label>
           </div>
           ${extraStepHtml}`;

      inspector.innerHTML = `
        <div class="ins-title">${isEvTab ? "🛗 Thông số Thang máy gia đình" : "🪜 Thông số Cầu thang bộ"}</div>
        ${tabBarHtml}
        ${dtWarnBox}
        ${stFemCard}
        <div style="font-size:10px;color:var(--muted);">💡 Click trực tiếp vào <b>Dầm chiếu tới (DT)</b> màu cam trên bản vẽ để neo cầu thang nhanh.</div>
        ${bodyHtml}
      `;
      document.getElementById("btnInsTabStair").onclick = () => { state.selectedKind = "stair"; state.selectedId = "stair"; helpers.renderAll(); };
      document.getElementById("btnInsTabElev").onclick = () => { state.selectedKind = "elevator"; state.selectedId = "elev"; helpers.renderAll(); };
      if (!state.locked) {
        if (!isEvTab) {
          const bindEl = (id, fn) => { const el = document.getElementById(id); if (el) el.onchange = fn; };
          bindEl("insSwEn", e => { helpers.pushUndo(); sw.enabled = e.target.checked; sw.full_bay = false; state.dirty = true; helpers.renderAll(); });
          bindEl("insSwType", e => { helpers.pushUndo(); sw.stair_type_code = e.target.value; if (["1_ve_thang", "thang_tron", "thang_xoan_oc"].includes(sw.stair_type_code)) sw.has_landing_beam = false; state.dirty = true; helpers.renderAll(); });
          bindEl("insSwDtId", e => { helpers.pushUndo(); sw.landing_dt_beam_id = e.target.value; sw.full_bay = false; sw.rect = null; if (ev.inside_stair_u3) ev.rect = null; state.dirty = true; helpers.renderAll(); });
          bindEl("insSwCtId", e => { helpers.pushUndo(); sw.foot_ct_beam_id = e.target.value; state.dirty = true; helpers.renderAll(); });
          bindEl("insSwDtAnc", e => { helpers.pushUndo(); sw.dt_anchor = e.target.value; sw.anchor = e.target.value; sw.dt_offset_m = 0; sw.full_bay = false; sw.rect = null; if (ev.inside_stair_u3) ev.rect = null; state.dirty = true; helpers.renderAll(); });
          bindEl("insSwDtSide", e => { helpers.pushUndo(); sw.dt_extend_side = Number(e.target.value) < 0 ? -1 : 1; sw.rect = null; if (ev.inside_stair_u3) ev.rect = null; state.dirty = true; helpers.renderAll(); });
          bindEl("insSwDtOff", e => { helpers.pushUndo(); sw.dt_offset_m = Number(e.target.value) || 0; sw.rect = null; if (ev.inside_stair_u3) ev.rect = null; state.dirty = true; helpers.renderAll(); });
          bindEl("insSwMirror", e => { helpers.pushUndo(); sw.mirror_flip = Boolean(e.target.checked); state.dirty = true; helpers.renderAll(); });
          const bFlipSide = document.getElementById("btnQuickFlipDtSide");
          if (bFlipSide) bFlipSide.onclick = () => { helpers.pushUndo(); sw.dt_extend_side = (Number(sw.dt_extend_side || 1) < 0) ? 1 : -1; sw.rect = null; if (ev.inside_stair_u3) ev.rect = null; state.dirty = true; helpers.renderAll(); };
          const bMir = document.getElementById("btnQuickMirrorStair");
          if (bMir) bMir.onclick = () => { helpers.pushUndo(); sw.mirror_flip = !Boolean(sw.mirror_flip); state.dirty = true; helpers.renderAll(); };
          bindEl("insSwDir", e => { helpers.pushUndo(); sw.span_direction = e.target.value; state.dirty = true; helpers.renderAll(); });
          bindEl("insSwFw", e => { helpers.pushUndo(); sw.flight_width_m = Math.max(0.8, Number(e.target.value) || 1.1); state.dirty = true; helpers.renderAll(); });
          bindEl("insSwW", e => { helpers.pushUndo(); sw.width_m = Math.max(0.8, Number(e.target.value) || 2.4); sw.full_bay = false; sw.rect = null; if (ev.inside_stair_u3) ev.rect = null; state.dirty = true; helpers.renderAll(); });
          bindEl("insSwL", e => { helpers.pushUndo(); sw.length_m = Math.max(0.8, Number(e.target.value) || 4.0); sw.full_bay = false; sw.rect = null; if (ev.inside_stair_u3) ev.rect = null; state.dirty = true; helpers.renderAll(); });
          bindEl("insSwS0", e => { helpers.pushUndo(); sw.start_story_index = Number(e.target.value) || 0; if (sw.end_story_index < sw.start_story_index) sw.end_story_index = sw.start_story_index; state.dirty = true; helpers.renderAll(); });
          bindEl("insSwS1", e => { helpers.pushUndo(); sw.end_story_index = Math.max(Number(sw.start_story_index || 0), Number(e.target.value) || 0); state.dirty = true; helpers.renderAll(); });
          bindEl("insSwSteps", e => { helpers.pushUndo(); sw.num_steps = Number(e.target.value) || 21; state.dirty = true; helpers.renderAll(); });
          bindEl("insSwTread", e => { helpers.pushUndo(); sw.tread_mm = Number(e.target.value) || 260; state.dirty = true; helpers.renderAll(); });
          bindEl("insSwWaist", e => { helpers.pushUndo(); sw.waist_mm = Number(e.target.value) || 130; state.dirty = true; helpers.renderAll(); });
          bindEl("insSwHasDcn", e => { helpers.pushUndo(); sw.has_landing_beam = e.target.checked; state.dirty = true; helpers.renderAll(); });
          bindEl("insSwLw", e => { helpers.pushUndo(); sw.landing_width_m = Math.max(0.9, Number(e.target.value) || 1.1); state.dirty = true; helpers.renderAll(); });
          bindEl("insSwDcnH", e => { helpers.pushUndo(); sw.landing_beam_h_mm = Number(e.target.value) || 300; state.dirty = true; helpers.renderAll(); });
          bindEl("insSwF1", e => { helpers.pushUndo(); sw.flight1_steps = Number(e.target.value) || 12; state.dirty = true; helpers.renderAll(); });
          bindEl("insSwMid", e => { helpers.pushUndo(); sw.middle_flight_steps = Number(e.target.value) || 3; state.dirty = true; helpers.renderAll(); });
          bindEl("insSwWSteps", e => { helpers.pushUndo(); sw.winder_steps_per_landing = Number(e.target.value) || 2; state.dirty = true; helpers.renderAll(); });
          bindEl("insSwWPos", e => { helpers.pushUndo(); sw.winder_landing_pos = e.target.value || "Dưới"; state.dirty = true; helpers.renderAll(); });
        } else {
          const bindEv = (id, fn) => { const el = document.getElementById(id); if (el) el.onchange = fn; };
          bindEv("insEvEn", e => { helpers.pushUndo(); ev.enabled = e.target.checked; ev.rect = null; state.dirty = true; helpers.renderAll(); });
          bindEv("insEvCap", e => { helpers.pushUndo(); ev.capacity_kg = Number(e.target.value) || 450; state.dirty = true; helpers.renderAll(); });
          bindEv("insEvShType", e => { helpers.pushUndo(); ev.shaft_type = e.target.value || "khung_btct"; state.dirty = true; helpers.renderAll(); });
          bindEv("insEvU3", e => { helpers.pushUndo(); ev.inside_stair_u3 = e.target.checked; ev.rect = null; state.dirty = true; helpers.renderAll(); });
          bindEv("insEvW", e => { helpers.pushUndo(); ev.shaft_w_m = Math.max(1.0, Number(e.target.value) || 1.6); ev.rect = null; state.dirty = true; helpers.renderAll(); });
          bindEv("insEvL", e => { helpers.pushUndo(); ev.shaft_l_m = Math.max(1.0, Number(e.target.value) || 1.6); ev.rect = null; state.dirty = true; helpers.renderAll(); });
          bindEv("insEvPitD", e => { helpers.pushUndo(); ev.pit_depth_m = Math.max(0.6, Number(e.target.value) || 1.4); state.dirty = true; helpers.renderAll(); });
          bindEv("insEvOhH", e => { helpers.pushUndo(); ev.overhead_beam_h_mm = Number(e.target.value) || 350; state.dirty = true; helpers.renderAll(); });
          bindEv("insEvPitW", e => { helpers.pushUndo(); ev.pit_wall_mm = Number(e.target.value) || 200; state.dirty = true; helpers.renderAll(); });
          bindEv("insEvPitS", e => { helpers.pushUndo(); ev.pit_slab_mm = Number(e.target.value) || 250; state.dirty = true; helpers.renderAll(); });
          bindEv("insEvBay", e => { helpers.pushUndo(); const sp = String(e.target.value || "0-0").split("-"); ev.bay_ix = Number(sp[0]) || 0; ev.bay_iy = Number(sp[1]) || 0; ev.rect = null; state.dirty = true; helpers.renderAll(); });
          bindEv("insEvAnc", e => { helpers.pushUndo(); ev.anchor = e.target.value || "Giữa ô"; ev.rect = null; state.dirty = true; helpers.renderAll(); });
        }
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
          const dx = cl.x2 - cl.x1, dy = cl.y2 - cl.y1;
          const ov = detectWallOverlapJS(state, cl);
          const matchedAll = [...ov.beamEmpty, ...ov.beamConflicts];

          if (matchedAll.length > 0) {
            if (ov.beamEmpty.length > 0) {
              helpers.pushUndo();
              ov.beamEmpty.forEach(w => {
                w.thickness_mm = preset.thickness_mm;
                w.brick_type = preset.brick_type;
                w.opening_ratio = Number(preset.default_opening || 0);
                w.align_mode = resolveWallAlignForBeam(w, cl, state.wallAlignMode || "center");
                w.height_mode = isCust ? "custom" : "auto";
                w.custom_height_m = custH;
              });
              const lastW = ov.beamEmpty[ov.beamEmpty.length - 1];
              state.selectedKind = "wall"; state.selectedId = lastW.segment_id; state.dirty = true;
            }
            if (ov.beamConflicts.length > 0) {
              const names = ov.beamConflicts.map(w => `${w.span_name} (${wallShortTag(w.thickness_mm, w.brick_type, 0)})`).join(", ");
              state.wallOverlapWarning = {
                kind: "beam_overlap",
                message: `Đoạn <b>${names}</b> đã có tường — đã chặn vẽ chồng để tránh đếm trùng tải trọng &amp; BOQ. Bấm <b>Ghi đè tường cũ</b> nếu muốn thay đổi loại tường.`,
                beamTargets: ov.beamConflicts.map(w => ({
                  segment_id: w.segment_id,
                  align_mode: resolveWallAlignForBeam(w, cl, state.wallAlignMode || "center")
                })),
                thickness_mm: preset.thickness_mm,
                brick_type: preset.brick_type,
                opening_ratio: Number(preset.default_opening || 0),
                height_mode: isCust ? "custom" : "auto",
                custom_height_m: custH
              };
              if (ov.beamEmpty.length === 0) {
                state.selectedKind = "wall"; state.selectedId = ov.beamConflicts[0].segment_id;
              }
            } else {
              state.wallOverlapWarning = null;
            }
          } else {
            const wid = `SPW-${state.storyIndex}-${(state.partitionWalls || []).length + 1}-${Date.now() % 10000}`;
            const defH = Number(state.defaultPartH || Math.max(1.0, (state.storyHeightM || 3.3) - 0.12));
            const newPw = {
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
            };
            if (ov.pwallConflicts.length > 0) {
              const pNames = ov.pwallConflicts.map(pw => `${pw.name} (${wallShortTag(pw.thickness_mm, pw.brick_type, 0)})`).join(", ");
              state.wallOverlapWarning = {
                kind: "pwall_overlap",
                message: `Vị trí này trùng với <b>${pNames}</b> — đã chặn tạo vách trùng để tránh đếm trùng tải trọng &amp; BOQ.`,
                conflictIds: ov.pwallConflicts.map(pw => pw.wall_id),
                pendingPwall: newPw
              };
              state.selectedKind = "pwall"; state.selectedId = ov.pwallConflicts[0].wall_id;
            } else {
              helpers.pushUndo();
              state.partitionWalls.push(newPw);
              state.wallOverlapWarning = null;
              state.selectedKind = "pwall"; state.selectedId = wid; state.dirty = true;
            }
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
      const dtg = targetEl.closest && targetEl.closest(".stair-dt-beam-node");
      if (dtg && !state.locked && state.stair) {
        const bid = dtg.getAttribute("data-beam-id");
        helpers.pushUndo();
        state.stair.enabled = true;
        state.stair.full_bay = false;
        state.stair.landing_dt_beam_id = bid;
        state.stair.rect = null;
        if (state.elevator && state.elevator.inside_stair_u3) state.elevator.rect = null;
        state.selectedKind = "stair"; state.selectedId = "stair"; state.dirty = true;
        helpers.renderAll();
        return true;
      }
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
      const pws = state.partitionWalls || [];
      pws.forEach((pw, idxP) => {
        if (pw.bay_mode === "Trống") {
          issues.push({ code: "AUD-PW-VOID", severity: "warning", id: pw.wall_id, title: `Tường ngăn '${pw.name}' đặt trên ô Trống`, detail: "Ô sàn không có bản đỡ — kiểm tra lại vị trí tường ngăn.", fixable: false });
        }
        const pdx = pw.x2_m - pw.x1_m, pdy = pw.y2_m - pw.y1_m, pL = Math.hypot(pdx, pdy);
        if (pL < 0.2) return;
        const ux = pdx / pL, uy = pdy / pL;
        for (let j = idxP + 1; j < pws.length; j++) {
          const pw2 = pws[j];
          const dx2 = pw2.x2_m - pw2.x1_m, dy2 = pw2.y2_m - pw2.y1_m, l2 = Math.hypot(dx2, dy2);
          if (l2 < 0.2) continue;
          if (Math.abs((dx2 / l2) * ux + (dy2 / l2) * uy) < 0.96) continue;
          const m2x = 0.5 * (pw2.x1_m + pw2.x2_m), m2y = 0.5 * (pw2.y1_m + pw2.y2_m);
          if (Math.abs((m2x - pw.x1_m) * (-uy) + (m2y - pw.y1_m) * ux) > 0.22) continue;
          const t1 = (pw2.x1_m - pw.x1_m) * ux + (pw2.y1_m - pw.y1_m) * uy;
          const t2 = (pw2.x2_m - pw.x1_m) * ux + (pw2.y2_m - pw.y1_m) * uy;
          const ovLen = Math.min(pL, Math.max(t1, t2)) - Math.max(0, Math.min(t1, t2));
          if (ovLen >= 0.25) {
            issues.push({ code: "AUD-WALL-OVERLAP", severity: "warning", id: pw.wall_id, title: `Trùng lập vách '${pw.name}' và '${pw2.name}' (chồng ${ovLen.toFixed(2)}m)`, detail: "Xóa bớt 1 đoạn tường trùng để tránh tính trùng tải trọng & khối lượng gạch xây.", fixable: false });
          }
        }
      });
    } else if (state.mode === "stairs") {
      const sw = state.stair;
      const sbSt = state.stairBeamStatus || {};
      if (sbSt.missing_dt) {
        issues.push({ code: "AUD-STAIR-NODT", severity: "warning", id: "stair", title: "Chưa có Dầm chiếu tới (DT) đỡ đỉnh cầu thang", detail: "Quay về Tab Dầm (lệnh DT + Enter) để vẽ mới hoặc gán vai trò DT cho dầm có sẵn.", fixable: false });
      }
      if (sbSt.missing_ct) {
        issues.push({ code: "AUD-STAIR-NOCT", severity: "warning", id: "stair", title: "Chưa có Dầm chân thang (CT) đỡ chân cầu thang", detail: "Quay về Tab Dầm / Đà kiềng (lệnh CT + Enter) để vẽ mới hoặc gán vai trò CT.", fixable: false });
      }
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
    resolveWallAlignForBeam,
    detectWallOverlapJS,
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
