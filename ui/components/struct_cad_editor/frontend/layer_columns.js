(function() {
  "use strict";

  const VALID_MODES = ["Cột biên", "Cột giữa", "Cột tự do"];

  function getGridBounds(state) {
    const gx = (state && state.gridX && state.gridX.length) ? state.gridX : [0, (state && state.widthM) || 4.5];
    const gy = (state && state.gridY && state.gridY.length) ? state.gridY : [0, (state && state.lengthM) || 16.5];
    return {
      gx, gy,
      xMin: Math.min(...gx), xMax: Math.max(...gx),
      yMin: Math.min(...gy), yMax: Math.max(...gy)
    };
  }

  function computeOuterBoundarySnap(xM, yM, state, snapIfInside, tolM) {
    const tol = (tolM !== undefined) ? tolM : 0.25;
    const b = getGridBounds(state);
    let sx = Number(xM || 0), sy = Number(yM || 0);
    let ex = 0, ey = 0;
    const dL = Math.abs(sx - b.xMin), dR = Math.abs(sx - b.xMax);
    const dF = Math.abs(sy - b.yMin), dB = Math.abs(sy - b.yMax);

    if (dL <= tol && dL <= dR) { sx = b.xMin; ex = 1; }
    else if (dR <= tol) { sx = b.xMax; ex = -1; }

    if (dF <= tol && dF <= dB) { sy = b.yMin; ey = 1; }
    else if (dB <= tol) { sy = b.yMax; ey = -1; }

    if (snapIfInside && ex === 0 && ey === 0) {
      const m = Math.min(dL, dR, dF, dB);
      if (m === dL) { sx = b.xMin; ex = 1; }
      else if (m === dR) { sx = b.xMax; ex = -1; }
      else if (m === dF) { sy = b.yMin; ey = 1; }
      else { sy = b.yMax; ey = -1; }
    }
    return { xM: Number(sx.toFixed(4)), yM: Number(sy.toFixed(4)), ex, ey };
  }

  function snapToNearestIntersection(xM, yM, state) {
    const b = getGridBounds(state);
    let bx = b.gx[0], dx = 1e9;
    for (const v of b.gx) { const d = Math.abs(v - xM); if (d < dx) { dx = d; bx = v; } }
    let by = b.gy[0], dy = 1e9;
    for (const v of b.gy) { const d = Math.abs(v - yM); if (d < dy) { dy = d; by = v; } }
    return { xM: Number(bx.toFixed(4)), yM: Number(by.toFixed(4)), dist: Math.hypot(dx, dy) };
  }

  function getPlacementMode(col) {
    if (col && VALID_MODES.includes(col.placement_mode)) return col.placement_mode;
    if (col && VALID_MODES.includes(col.edge_align)) return col.edge_align;
    if (col && col.kind === "grid") {
      if (Math.hypot(col.move_dx_m || 0, col.move_dy_m || 0) > 0.01) return "Cột tự do";
      if ((col.edge_x || 0) !== 0 || (col.edge_y || 0) !== 0) return "Cột biên";
      return "Cột giữa";
    }
    if (col && ((col.edge_x || 0) !== 0 || (col.edge_y || 0) !== 0)) return "Cột biên";
    return "Cột tự do";
  }

  function inferInitialCustomMode(xM, yM, state) {
    const ob = computeOuterBoundarySnap(xM, yM, state, false, 0.18);
    if (ob.ex !== 0 || ob.ey !== 0) {
      return { mode: "Cột biên", xM: ob.xM, yM: ob.yM, ex: ob.ex, ey: ob.ey };
    }
    const gi = snapToNearestIntersection(xM, yM, state);
    if (gi.dist <= 0.15) {
      return { mode: "Cột giữa", xM: gi.xM, yM: gi.yM, ex: 0, ey: 0 };
    }
    return { mode: "Cột tự do", xM: Number(xM.toFixed(3)), yM: Number(yM.toFixed(3)), ex: 0, ey: 0 };
  }

  function applyPlacementModeToCol(col, newMode, state) {
    const mode = VALID_MODES.includes(newMode) ? newMode : "Cột tự do";
    const curG = computeColGeom(col, state);
    col.placement_mode = mode;
    col.edge_align = mode;

    if (mode === "Cột biên") {
      if (col.kind === "grid") {
        col.move_dx_m = 0;
        col.move_dy_m = 0;
        const ob = computeOuterBoundarySnap(col.x_grid_m, col.y_grid_m, state, false, 0.25);
        col.edge_x = ob.ex;
        col.edge_y = ob.ey;
      } else {
        const ob = computeOuterBoundarySnap(curG.xc, curG.yc, state, true, 0.25);
        col.x_grid_m = ob.xM;
        col.y_grid_m = ob.yM;
        col.edge_x = ob.ex;
        col.edge_y = ob.ey;
      }
    } else if (mode === "Cột giữa") {
      col.edge_x = 0;
      col.edge_y = 0;
      if (col.kind === "grid") {
        col.move_dx_m = 0;
        col.move_dy_m = 0;
      } else {
        const gi = snapToNearestIntersection(curG.xc, curG.yc, state);
        col.x_grid_m = gi.xM;
        col.y_grid_m = gi.yM;
      }
    } else {
      // Cột tự do: giữ nguyên tâm hiện tại (không giật nhảy) để kéo thả/Move tự do
      col.edge_x = 0;
      col.edge_y = 0;
      if (col.kind === "grid") {
        col.move_dx_m = Number((curG.xc - col.x_grid_m).toFixed(4));
        col.move_dy_m = Number((curG.yc - col.y_grid_m).toFixed(4));
      } else {
        col.x_grid_m = Number(curG.xc.toFixed(4));
        col.y_grid_m = Number(curG.yc.toFixed(4));
      }
    }
  }

  function evalSizeWarn(bMm, hMm, recB, recH) {
    const bi = Math.max(100, Number(bMm || 200));
    const hi = Math.max(100, Number(hMm || 300));
    const rb = Math.max(200, Number(recB || 200));
    const rh = Math.max(200, Number(recH || 300));
    const aCur = bi * hi, aRec = rb * rh;
    const tooThin = Math.min(bi, hi) < 200;
    const smallerArea = aCur < aRec;
    const smallerSide = Math.min(bi, hi) < Math.min(rb, rh) || Math.max(bi, hi) < Math.max(rb, rh);
    if (!tooThin && !smallerArea && !smallerSide) {
      return { warn: false, msg: `Đạt sơ bộ (${bi}×${hi} ≥ ${rb}×${rh} mm)` };
    }
    const pct = Math.round(((aRec - aCur) / Math.max(1, aRec)) * 100);
    if (tooThin) return { warn: true, msg: `⚠️ Cạnh nhỏ ${Math.min(bi, hi)}mm < 200mm & nhỏ hơn sơ bộ ${rb}×${rh}mm` };
    if (smallerArea) return { warn: true, msg: `⚠️ ${bi}×${hi} nhỏ hơn sơ bộ ${rb}×${rh}mm (giảm ${pct}% tiết diện)` };
    return { warn: true, msg: `⚠️ ${bi}×${hi} có cạnh nhỏ hơn sơ bộ ${rb}×${rh}mm` };
  }

  function computeColGeom(col, state) {
    const bMm = Math.max(100, Number(col.b_mm || 200));
    const hMm = Math.max(100, Number(col.h_mm || 300));
    const ori = (Number(col.orientation_deg || 0) === 90) ? 90 : 0;
    const dimX = (ori === 90 ? bMm : hMm) / 1000.0;
    const dimY = (ori === 90 ? hMm : bMm) / 1000.0;

    const xg = Number(col.x_grid_m || 0);
    const yg = Number(col.y_grid_m || 0);
    const mdx = Number(col.move_dx_m || 0);
    const mdy = Number(col.move_dy_m || 0);
    const mode = getPlacementMode(col);

    let ex = Number(col.edge_x || 0);
    let ey = Number(col.edge_y || 0);
    if (mode === "Cột biên") {
      if (state) {
        const ob = computeOuterBoundarySnap(xg + mdx, yg + mdy, state, col.kind === "custom", 0.25);
        ex = ob.ex;
        ey = ob.ey;
        col.edge_x = ex;
        col.edge_y = ey;
      }
    } else {
      ex = 0;
      ey = 0;
    }

    const xc = xg + ex * 0.5 * dimX + mdx;
    const yc = yg + ey * 0.5 * dimY + mdy;
    return {
      dimX, dimY, xc, yc, ex, ey, mode,
      x0: xc - 0.5 * dimX, x1: xc + 0.5 * dimX,
      y0: yc - 0.5 * dimY, y1: yc + 0.5 * dimY,
      dxMm: Math.round((xc - xg) * 1000),
      dyMm: Math.round((yc - yg) * 1000)
    };
  }

  function checkPlanted(col, geom, state) {
    const isBottom = (state.storyIndex === -1) || (state.storyIndex === 0 && !state.hasBasement);
    if (isBottom) return false;
    const ghosts = state.ghostColumns || [];
    if (!ghosts.length) return (col.kind === "custom");
    const tol = 0.02;
    for (const g of ghosts) {
      if (geom.x0 <= g.x1_m + tol && geom.x1 >= g.x0_m - tol && geom.y0 <= g.y1_m + tol && geom.y1 >= g.y0_m - tol) {
        return false;
      }
    }
    return true;
  }

  function nearestVal(arr, val) {
    let best = arr[0] || 0, bd = 1e9, bi = 0;
    for (let i = 0; i < arr.length; i++) {
      const d = Math.abs(arr[i] - val);
      if (d < bd) { bd = d; best = arr[i]; bi = i; }
    }
    return { val: best, idx: bi, dist: bd };
  }

  function analyzeColFemJS(col, geom, isPlanted, state) {
    const gx = state.gridX || [0, state.widthM];
    const gy = state.gridY || [0, state.lengthM];
    const gxL = state.gridXLabels || gx.map((_, i) => String(i + 1));
    const gyL = state.gridYLabels || gy.map((_, i) => String.fromCharCode(65 + i));
    const nx = nearestVal(gx, geom.xc);
    const ny = nearestVal(gy, geom.yc);
    const distNode = Math.hypot(nx.dist, ny.dist);
    const onGridLine = (nx.dist <= 0.20 || ny.dist <= 0.20);
    const nearAxX = gxL[nx.idx] || String(nx.idx + 1);
    const nearAxY = gyL[ny.idx] || String.fromCharCode(65 + ny.idx);

    if (col.kind === "grid") {
      const moveDist = Math.hypot(col.move_dx_m || 0, col.move_dy_m || 0);
      const dxMm = Math.round((col.move_dx_m || 0) * 1000);
      const dyMm = Math.round((col.move_dy_m || 0) * 1000);
      if (moveDist <= 0.01) {
        return {
          status: "ok",
          badge: "✅ Nút khung FEM",
          tag: "",
          severity: "ok",
          msg: `Cột chính nằm đúng nút giao trục ${col.axis_id}. FEM 2D/3D liên kết cứng với dầm chính/dọc tại nút khung (đã xét lệch tâm ép biên).`
        };
      }
      if (moveDist <= 0.15) {
        return {
          status: "eccentric",
          badge: "⚠️ Lệch nút lưới",
          tag: `⚠ Lệch (${dxMm >= 0 ? "+" : ""}${dxMm},${dyMm >= 0 ? "+" : ""}${dyMm})`,
          severity: "warn",
          msg: `Cột chính trục ${col.axis_id} dịch (${dxMm >= 0 ? "+" : ""}${dxMm}, ${dyMm >= 0 ? "+" : ""}${dyMm}) mm (≤ 150 mm). FEM vẫn quy về nút khung gốc và cộng mô-men lệch tâm bổ sung M = N·e.`
        };
      }
      return {
        status: "off_grid_main",
        badge: "🚨 Rời lưới trục!",
        tag: "🚨 RỜI LƯỚI!",
        severity: "danger",
        msg: `CẢNH BÁO NỘI LỰC: Cột chính trục ${col.axis_id} đã rời nút lưới (${dxMm >= 0 ? "+" : ""}${dxMm}, ${dyMm >= 0 ? "+" : ""}${dyMm} mm > 150 mm)! Khung FEM 2D/3D vẫn liên kết dầm tại nút gốc — kéo lệch quá xa sẽ làm sai nhịp & phân phối mô-men. Hãy đưa về đúng nút trục hoặc chuyển sang Cột cấy/bổ sung!`
      };
    }

    if (isPlanted) {
      if (onGridLine) {
        const beamAx = (ny.dist <= nx.dist) ? `trục ${nearAxY} (dầm phương X)` : `trục ${nearAxX} (dầm phương Y)`;
        return {
          status: "planted_on_beam",
          badge: "⚠️ Cột cấy / Dầm",
          tag: "⚠ CỘT CẤY",
          severity: "warn",
          msg: `CÁCH TÍNH NỘI LỰC (CỘT CẤY TRÊN DẦM CHUYỂN): Nằm dọc theo ${beamAx}, không có cột dưới đỡ. FEM tự đồng bộ sang PlantedColumnConfig, đặt tải tập trung P lên dầm chuyển tầng dưới & tính cốt treo/vai bò Bước 4.`
        };
      }
      return {
        status: "planted_on_slab",
        badge: "🚨 Cấy giữa sàn!",
        tag: "🚨 CẤY GIỮA SÀN",
        severity: "danger",
        msg: `CẢNH BÁO NỘI LỰC (CỘT CẤY GIỮA Ô SÀN — KHÔNG DÍNH TRỤC DẦM): Cách trục gần nhất ${Math.min(nx.dist, ny.dist).toFixed(2)} m. FEM chỉ quy đổi gần đúng về dầm lưới gần nhất (nguy cơ CHỌC THỦNG SÀN!). Bắt buộc vẽ thêm Dầm phụ chuyển ở Tab 2 hoặc dời cột về đường trục dầm!`
      };
    }

    return {
      status: "off_grid_ground",
      badge: "ℹ️ Cột ngoài lưới",
      tag: "ℹ NGOÀI LƯỚI",
      severity: "info",
      msg: `CÁCH TÍNH NỘI LỰC (CỘT ĐỘC LẬP NGOÀI LƯỚI): Cách nút ${nearAxX}-${nearAxY} ${distNode.toFixed(2)} m. Cột KHÔNG thuộc khung phẳng 2D trục chính; được kiểm tra tải đứng cục bộ & thống kê BOQ nhưng KHÔNG tự sinh đài móng riêng trong lưới trục chính.`
    };
  }

  function renderColumnsSVG(svg, state, worldToSvg) {
    const dark = state.dark;
    const PX_M = state.PX_M;
    const gridCol = dark ? "rgba(148,163,184,0.34)" : "rgba(71,85,105,0.38)";
    const dimCol = dark ? "#94a3b8" : "#334155";
    const txtCol = dark ? "#f1f5f9" : "#0f172a";
    const pillBg = dark ? "rgba(8,15,28,0.88)" : "rgba(255,255,255,0.92)";

    const W = state.widthM * PX_M;
    const L = state.lengthM * PX_M;
    const spanW = state.landscape ? L : W;
    const spanH = state.landscape ? W : L;

    let parts = [];
    parts.push(`<defs>
      <pattern id="cadDotGrid" width="30" height="30" patternUnits="userSpaceOnUse">
        <circle cx="1" cy="1" r="0.9" fill="${dark ? 'rgba(148,163,184,0.14)' : 'rgba(100,116,139,0.16)'}"/>
      </pattern>
    </defs>`);
    parts.push(`<rect x="0" y="0" width="100%" height="100%" fill="url(#cadDotGrid)"/>`);
    parts.push(`<g id="viewport" transform="translate(${state.tx},${state.ty}) scale(${state.scale})">`);

    // 1. Khung biên khu đất
    parts.push(`<rect x="0" y="0" width="${spanW}" height="${spanH}" fill="${dark ? 'rgba(15,23,42,0.45)' : 'rgba(248,250,252,0.75)'}" stroke="${dark ? '#334155' : '#94a3b8'}" stroke-width="1.4"/>`);

    // 2. Lưới trục, bong bóng trục TCVN & chuỗi Dim bước cột bên ngoài
    const gx = state.gridX || [0, state.widthM];
    const gy = state.gridY || [0, state.lengthM];
    const gxL = state.gridXLabels || gx.map((_, i) => String(i + 1));
    const gyL = state.gridYLabels || gy.map((_, i) => String.fromCharCode(65 + i));

    gx.forEach((xM, i) => {
      const p0 = worldToSvg(xM, 0), p1 = worldToSvg(xM, state.lengthM);
      if (!state.landscape) {
        parts.push(`<line x1="${p0.x}" y1="${-40}" x2="${p0.x}" y2="${spanH + 56}" stroke="${gridCol}" stroke-width="1.1" stroke-dasharray="9 4 2 4"/>`);
        parts.push(`<circle cx="${p0.x}" cy="${spanH + 72}" r="14" fill="${dark ? '#1e293b' : '#fff'}" stroke="#38bdf8" stroke-width="1.5"/>`);
        parts.push(`<text x="${p0.x}" y="${spanH + 76}" text-anchor="middle" fill="${txtCol}" font-size="11" font-weight="700">${gxL[i] || (i + 1)}</text>`);
      } else {
        parts.push(`<line x1="${-40}" y1="${p0.y}" x2="${spanW + 56}" y2="${p1.y}" stroke="${gridCol}" stroke-width="1.1" stroke-dasharray="9 4 2 4"/>`);
        parts.push(`<circle cx="${-58}" cy="${p0.y}" r="14" fill="${dark ? '#1e293b' : '#fff'}" stroke="#38bdf8" stroke-width="1.5"/>`);
        parts.push(`<text x="${-58}" y="${p0.y + 4}" text-anchor="middle" fill="${txtCol}" font-size="11" font-weight="700">${gxL[i] || (i + 1)}</text>`);
      }
    });

    gy.forEach((yM, i) => {
      const p0 = worldToSvg(0, yM), p1 = worldToSvg(state.widthM, yM);
      if (!state.landscape) {
        parts.push(`<line x1="${-56}" y1="${p0.y}" x2="${spanW + 40}" y2="${p1.y}" stroke="${gridCol}" stroke-width="1.1" stroke-dasharray="9 4 2 4"/>`);
        parts.push(`<circle cx="${-72}" cy="${p0.y}" r="14" fill="${dark ? '#1e293b' : '#fff'}" stroke="#38bdf8" stroke-width="1.5"/>`);
        parts.push(`<text x="${-72}" y="${p0.y + 4}" text-anchor="middle" fill="${txtCol}" font-size="11" font-weight="700">${gyL[i] || String.fromCharCode(65 + i)}</text>`);
      } else {
        parts.push(`<line x1="${p0.x}" y1="${-40}" x2="${p1.x}" y2="${spanH + 56}" stroke="${gridCol}" stroke-width="1.1" stroke-dasharray="9 4 2 4"/>`);
        parts.push(`<circle cx="${p0.x}" cy="${spanH + 72}" r="14" fill="${dark ? '#1e293b' : '#fff'}" stroke="#38bdf8" stroke-width="1.5"/>`);
        parts.push(`<text x="${p0.x}" y="${spanH + 76}" text-anchor="middle" fill="${txtCol}" font-size="11" font-weight="700">${gyL[i] || String.fromCharCode(65 + i)}</text>`);
      }
    });

    if (state.showDims) {
      for (let i = 0; i < gy.length - 1; i++) {
        const a = worldToSvg(0, gy[i]), b = worldToSvg(0, gy[i + 1]);
        const dMm = Math.round((gy[i + 1] - gy[i]) * 1000);
        if (!state.landscape) {
          const dx = -34;
          parts.push(`<line x1="${dx}" y1="${a.y}" x2="${dx}" y2="${b.y}" stroke="${dimCol}" stroke-width="1"/>`);
          parts.push(`<line x1="${dx - 5}" y1="${a.y}" x2="${dx + 5}" y2="${a.y}" stroke="${dimCol}" stroke-width="1.2"/>`);
          parts.push(`<line x1="${dx - 5}" y1="${b.y}" x2="${dx + 5}" y2="${b.y}" stroke="${dimCol}" stroke-width="1.2"/>`);
          parts.push(`<text x="${dx - 6}" y="${(a.y + b.y) * 0.5}" text-anchor="middle" fill="${dimCol}" font-size="9.5" font-weight="600" transform="rotate(-90 ${dx - 6} ${(a.y + b.y) * 0.5})">${dMm}</text>`);
        } else {
          const dy = spanH + 34;
          parts.push(`<line x1="${a.x}" y1="${dy}" x2="${b.x}" y2="${dy}" stroke="${dimCol}" stroke-width="1"/>`);
          parts.push(`<line x1="${a.x}" y1="${dy - 5}" x2="${a.x}" y2="${dy + 5}" stroke="${dimCol}" stroke-width="1.2"/>`);
          parts.push(`<line x1="${b.x}" y1="${dy - 5}" x2="${b.x}" y2="${dy + 5}" stroke="${dimCol}" stroke-width="1.2"/>`);
          parts.push(`<text x="${(a.x + b.x) * 0.5}" y="${dy - 5}" text-anchor="middle" fill="${dimCol}" font-size="9.5" font-weight="600">${dMm}</text>`);
        }
      }
      for (let i = 0; i < gx.length - 1; i++) {
        const a = worldToSvg(gx[i], 0), b = worldToSvg(gx[i + 1], 0);
        const dMm = Math.round((gx[i + 1] - gx[i]) * 1000);
        if (!state.landscape) {
          const dy = spanH + 34;
          parts.push(`<line x1="${a.x}" y1="${dy}" x2="${b.x}" y2="${dy}" stroke="${dimCol}" stroke-width="1"/>`);
          parts.push(`<line x1="${a.x}" y1="${dy - 5}" x2="${a.x}" y2="${dy + 5}" stroke="${dimCol}" stroke-width="1.2"/>`);
          parts.push(`<line x1="${b.x}" y1="${dy - 5}" x2="${b.x}" y2="${dy + 5}" stroke="${dimCol}" stroke-width="1.2"/>`);
          parts.push(`<text x="${(a.x + b.x) * 0.5}" y="${dy - 5}" text-anchor="middle" fill="${dimCol}" font-size="9.5" font-weight="600">${dMm}</text>`);
        } else {
          const dx = -34;
          parts.push(`<line x1="${dx}" y1="${a.y}" x2="${dx}" y2="${b.y}" stroke="${dimCol}" stroke-width="1"/>`);
          parts.push(`<line x1="${dx - 5}" y1="${a.y}" x2="${dx + 5}" y2="${a.y}" stroke="${dimCol}" stroke-width="1.2"/>`);
          parts.push(`<line x1="${dx - 5}" y1="${b.y}" x2="${dx + 5}" y2="${b.y}" stroke="${dimCol}" stroke-width="1.2"/>`);
          parts.push(`<text x="${dx - 6}" y="${(a.y + b.y) * 0.5}" text-anchor="middle" fill="${dimCol}" font-size="9.5" font-weight="600" transform="rotate(-90 ${dx - 6} ${(a.y + b.y) * 0.5})">${dMm}</text>`);
        }
      }
    }

    // 3. Bóng mờ cột tầng dưới (Ghost Underlay)
    if (state.showGhost && (state.ghostColumns || []).length > 0) {
      state.ghostColumns.forEach(g => {
        const pA = worldToSvg(g.x0_m, g.y0_m), pB = worldToSvg(g.x1_m, g.y1_m);
        const rx = Math.min(pA.x, pB.x), ry = Math.min(pA.y, pB.y);
        const rw = Math.max(8, Math.abs(pB.x - pA.x)), rh = Math.max(8, Math.abs(pB.y - pA.y));
        parts.push(`<rect x="${rx}" y="${ry}" width="${rw}" height="${rh}" fill="rgba(148,163,184,0.10)" stroke="#94a3b8" stroke-opacity="0.55" stroke-width="1.2" stroke-dasharray="3 2"/>`);
      });
    }

    // 4. Vẽ các cột chính + cột vẽ thêm + Dây nối nút gốc + Cảnh báo FEM & < SB
    let activeCount = 0, plantedCount = 0, smallCount = 0, femWarnCount = 0;
    (state.columns || []).forEach(col => {
      if (!col.active) return;
      activeCount += 1;
      const g = computeColGeom(col, state);
      const sz = evalSizeWarn(col.b_mm, col.h_mm, col.rec_b_mm, col.rec_h_mm);
      const isPlanted = checkPlanted(col, g, state);
      const fem = analyzeColFemJS(col, g, isPlanted, state);
      col.is_planted = isPlanted;
      col.is_smaller_than_prelim = sz.warn;
      col.fem_status = fem.status;
      if (isPlanted) plantedCount += 1;
      if (sz.warn) smallCount += 1;
      if (fem.severity !== "ok") femWarnCount += 1;

      const pA = worldToSvg(g.x0, g.y0), pB = worldToSvg(g.x1, g.y1);
      const pC = worldToSvg(g.xc, g.yc);
      const rx = Math.min(pA.x, pB.x), ry = Math.min(pA.y, pB.y);
      const rw = Math.max(10, Math.abs(pB.x - pA.x)), rh = Math.max(10, Math.abs(pB.y - pA.y));
      const isSel = (col.id === state.selectedId);

      const isMoved = (Math.abs(col.move_dx_m || 0) > 0.005 || Math.abs(col.move_dy_m || 0) > 0.005);
      if (col.kind === "grid" && isMoved) {
        const pOrig = worldToSvg(col.x_grid_m, col.y_grid_m);
        const linkCol = (fem.status === "off_grid_main") ? "#ef4444" : "#f59e0b";
        parts.push(`<line x1="${pOrig.x}" y1="${pOrig.y}" x2="${pC.x}" y2="${pC.y}" stroke="${linkCol}" stroke-width="1.8" stroke-dasharray="4 2"/>`);
        parts.push(`<circle cx="${pOrig.x}" cy="${pOrig.y}" r="4.5" fill="none" stroke="${linkCol}" stroke-width="1.8"/>`);
      }

      if (state.showDims && (col.kind === "custom" || isMoved || isSel)) {
        const nx = nearestVal(gx, g.xc);
        const ny = nearestVal(gy, g.yc);
        if (nx.dist > 0.03) {
          const pRefX = worldToSvg(nx.val, g.yc);
          parts.push(`<line x1="${pRefX.x}" y1="${pRefX.y}" x2="${pC.x}" y2="${pC.y}" stroke="#f87171" stroke-width="1.3" stroke-dasharray="4 3"/>`);
          const mx = (pRefX.x + pC.x) * 0.5, my = (pRefX.y + pC.y) * 0.5;
          parts.push(`<rect x="${mx - 24}" y="${my - 13}" width="48" height="12" rx="3" fill="${pillBg}" stroke="#f87171" stroke-width="0.7"/>`);
          parts.push(`<text x="${mx}" y="${my - 4}" text-anchor="middle" fill="#f87171" font-size="8.2" font-weight="700">${Math.round(nx.dist * 1000)}</text>`);
        }
        if (ny.dist > 0.03) {
          const pRefY = worldToSvg(g.xc, ny.val);
          parts.push(`<line x1="${pRefY.x}" y1="${pRefY.y}" x2="${pC.x}" y2="${pC.y}" stroke="#4ade80" stroke-width="1.3" stroke-dasharray="4 3"/>`);
          const mx = (pRefY.x + pC.x) * 0.5, my = (pRefY.y + pC.y) * 0.5;
          parts.push(`<rect x="${mx - 24}" y="${my + 2}" width="48" height="12" rx="3" fill="${pillBg}" stroke="#4ade80" stroke-width="0.7"/>`);
          parts.push(`<text x="${mx}" y="${my + 11}" text-anchor="middle" fill="#4ade80" font-size="8.2" font-weight="700">${Math.round(ny.dist * 1000)}</text>`);
        }
      }

      let fillCol = dark ? "#38bdf8" : "#0284c7";
      let strokeCol = dark ? "#e0f2fe" : "#0f172a";
      if (fem.severity === "danger") { fillCol = "#ef4444"; strokeCol = "#fecaca"; }
      else if (isPlanted || fem.severity === "warn") { fillCol = "#f97316"; strokeCol = "#fed7aa"; }
      else if (sz.warn) { fillCol = "#ef4444"; strokeCol = "#fecaca"; }
      else if (col.kind === "custom") { fillCol = "#22c55e"; strokeCol = "#bbf7d0"; }

      const selHalo = isSel
        ? `<rect x="${rx - 5}" y="${ry - 5}" width="${rw + 10}" height="${rh + 10}" rx="3" fill="rgba(56,189,248,0.22)" stroke="#38bdf8" stroke-width="2" stroke-dasharray="4 2"/>`
        : "";

      const lbl1 = `${col.id} (${col.b_mm}×${col.h_mm})`;
      let tagWarn = "";
      let tagCol = "#fbbf24";
      if (fem.severity === "danger") { tagWarn = fem.tag; tagCol = "#f87171"; }
      else if (isPlanted) { tagWarn = "⚠ CỘT CẤY"; tagCol = "#fb923c"; }
      else if (sz.warn) { tagWarn = "⚠ < SB"; tagCol = "#f87171"; }
      else if (fem.tag) { tagWarn = fem.tag; tagCol = (fem.severity === "info") ? "#38bdf8" : "#fbbf24"; }

      const tw = Math.max(lbl1.length * 5.0 + 10, tagWarn ? tagWarn.length * 5.4 + 10 : 0);
      const ly = ry - (tagWarn ? 28 : 16);

      parts.push(`<g class="col-node" data-id="${col.id}" style="cursor:${state.locked ? 'pointer' : 'move'};">
        ${selHalo}
        <rect x="${rx}" y="${ry}" width="${rw}" height="${rh}" fill="${fillCol}" fill-opacity="0.80" stroke="${strokeCol}" stroke-width="${isSel ? 2.4 : 1.5}"/>
        <circle cx="${pC.x}" cy="${pC.y}" r="2.2" fill="#fff"/>
        <rect x="${pC.x - tw * 0.5}" y="${ly}" width="${tw}" height="${tagWarn ? 24 : 13}" rx="3" fill="${pillBg}" stroke="${isSel ? '#38bdf8' : (tagWarn ? tagCol : 'none')}" stroke-width="0.9"/>
        <text x="${pC.x}" y="${ly + 9.5}" text-anchor="middle" fill="${txtCol}" font-size="8.4" font-weight="700">${lbl1}</text>
        ${tagWarn ? `<text x="${pC.x}" y="${ly + 20.5}" text-anchor="middle" fill="${tagCol}" font-size="8" font-weight="800">${tagWarn}</text>` : ""}
      </g>`);
    });

    const oP = worldToSvg(0, 0);
    parts.push(`<circle cx="${oP.x}" cy="${oP.y}" r="4.5" fill="#fbbf24" stroke="#0f172a" stroke-width="1.2"/>`);

    if (window.CadOsnapTools) {
      parts.push(window.CadOsnapTools.renderTransformPreviewSVG(state, worldToSvg));
      parts.push(window.CadOsnapTools.renderOsnapMarkerSVG(state.activeSnap, worldToSvg, dark));
    }

    parts.push(`</g>`);
    svg.innerHTML = parts.join("");

    return { activeCount, plantedCount, smallCount, femWarnCount };
  }

  window.StructColLayer = {
    VALID_MODES,
    computeOuterBoundarySnap,
    snapToNearestIntersection,
    getPlacementMode,
    inferInitialCustomMode,
    applyPlacementModeToCol,
    evalSizeWarn,
    computeColGeom,
    checkPlanted,
    analyzeColFemJS,
    renderColumnsSVG
  };
})();
