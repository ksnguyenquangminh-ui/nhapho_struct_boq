(function() {
  "use strict";

  const LAYER_ORDER = ["foundations", "slabs", "beams", "columns", "walls", "stairs"];
  const LAYER_META = {
    foundations: { label: "Móng & Giằng móng", color: "#38bdf8" },
    slabs:       { label: "Sàn & Lỗ mở",       color: "#2dd4bf" },
    beams:       { label: "Dầm / Đà kiềng",    color: "#94a3b8" },
    columns:     { label: "Cột / Cổ cột",      color: "#e2e8f0" },
    walls:       { label: "Tường & Vách ngăn", color: "#f97316" },
    stairs:      { label: "Cầu thang / TM",    color: "#f59e0b" }
  };

  function canToggleLayersInMode(state) {
    return Boolean(state && state.mode === "overview");
  }

  function getLayerConfig(state, key) {
    const mat = state.layerMatrix || {};
    const cfg = mat[key] || { state: "OFF", visible: false, editable: false, dashed: false, reference: false };
    const allowToggle = canToggleLayersInMode(state);
    const ov = allowToggle ? (state.layerVisOverride || {}) : {};
    const vis = (allowToggle && ov[key] !== undefined) ? Boolean(ov[key]) : Boolean(cfg.visible);
    return {
      state: cfg.state || "OFF",
      visible: cfg.editable ? true : vis,
      editable: Boolean(cfg.editable),
      dashed: Boolean(cfg.dashed),
      reference: Boolean(cfg.reference) || (!cfg.editable && vis)
    };
  }

  function isLayerVisible(state, key) {
    return getLayerConfig(state, key).visible;
  }

  function renderLayerMenuHTML(state) {
    const allowToggle = canToggleLayersInMode(state);
    let html = `<div style="font-weight:700;font-size:11.2px;border-bottom:1px solid var(--border);padding-bottom:4px;display:flex;justify-content:space-between;align-items:center;">
      <span>📑 ${allowToggle ? "Quản lý Layer bản vẽ" : "Trạng thái Layer (Chỉ xem)"}</span>
      ${allowToggle ? `<button class="btn" id="btnResetLayers" style="min-height:20px;padding:1px 6px;font-size:10px;">Mặc định</button>` : `<span style="font-size:9.5px;color:var(--muted);">🔒 Khóa</span>`}
    </div>`;
    if (!allowToggle) {
      html += `<div style="font-size:10px;color:var(--muted);padding:2px 2px 4px;line-height:1.35;">Chế độ chỉ xem theo từng bước thiết kế. Chỉ bật/tắt tự do tại <b>Tab Sơ bộ toàn nhà</b>.</div>`;
    }
    if (state && state.mode === "grid") {
      html += `<label class="osnap-item" style="justify-content:flex-start;cursor:default;opacity:0.95;">
        <input type="checkbox" class="chk-cad-layer" data-layer="grid" checked disabled/>
        <span class="osnap-dot" style="background:#f87171;"></span>
        <span>Lưới trục chuẩn X–Y</span>
        <span style="margin-left:auto;font-size:9.5px;padding:1px 5px;border-radius:4px;background:rgba(34,197,94,0.20);color:#4ade80;font-weight:800;">EDIT</span>
      </label>`;
    }
    LAYER_ORDER.forEach(k => {
      const c = getLayerConfig(state, k);
      const m = LAYER_META[k];
      const badge = c.editable
        ? `<span style="margin-left:auto;font-size:9.5px;padding:1px 5px;border-radius:4px;background:rgba(34,197,94,0.20);color:#4ade80;font-weight:800;">EDIT</span>`
        : (c.visible
            ? `<span style="margin-left:auto;font-size:9.5px;padding:1px 5px;border-radius:4px;background:rgba(56,189,248,0.16);color:#38bdf8;font-weight:700;">${allowToggle ? "VIEW" : (c.dashed ? "REF đứt" : "REF")}</span>`
            : `<span style="margin-left:auto;font-size:9.5px;color:var(--muted);">OFF</span>`);
      const disAttr = (!allowToggle || c.editable) ? "disabled" : "";
      const rowStyle = allowToggle ? "justify-content:flex-start;" : "justify-content:flex-start;cursor:default;opacity:0.86;";
      html += `<label class="osnap-item" style="${rowStyle}">
        <input type="checkbox" class="chk-cad-layer" data-layer="${k}" ${c.visible ? "checked" : ""} ${disAttr}/>
        <span class="osnap-dot" style="background:${m.color};"></span>
        <span>${m.label}</span>
        ${badge}
      </label>`;
    });
    return html;
  }

  function bindLayerMenuEvents(menuEl, state, renderAll) {
    if (!menuEl || !canToggleLayersInMode(state)) return;
    menuEl.querySelectorAll(".chk-cad-layer").forEach(chk => {
      chk.onchange = e => {
        const k = e.target.getAttribute("data-layer");
        if (!state.layerVisOverride) state.layerVisOverride = {};
        state.layerVisOverride[k] = Boolean(e.target.checked);
        renderAll();
      };
    });
    const rst = menuEl.querySelector("#btnResetLayers");
    if (rst) {
      rst.onclick = () => {
        state.layerVisOverride = {};
        renderAll();
      };
    }
  }

  function _drawRefSlabs(slabs, openings, worldToSvg, dark, opacity) {
    let out = [];
    const op = opacity || 0.16;
    (slabs || []).forEach(p => {
      if (p.active === false || p.mode === "Trống") return;
      const col = (p.mode === "Ban công") ? "#38bdf8" : ((p.mode === "Cầu thang") ? "#f59e0b" : "#14b8a6");
      if (Array.isArray(p.points) && p.points.length >= 3) {
        const ptsStr = p.points.map(pt => {
          const sp = worldToSvg(Number(pt[0]), Number(pt[1]));
          return `${sp.x.toFixed(1)},${sp.y.toFixed(1)}`;
        }).join(" ");
        out.push(`<polygon points="${ptsStr}" fill="${col}" fill-opacity="${op}" stroke="${col}" stroke-opacity="0.38" stroke-width="0.9" pointer-events="none"/>`);
      } else {
        const a = worldToSvg(p.x0_m, p.y0_m), b = worldToSvg(p.x1_m, p.y1_m);
        const rx = Math.min(a.x, b.x), ry = Math.min(a.y, b.y);
        const rw = Math.abs(b.x - a.x), rh = Math.abs(b.y - a.y);
        out.push(`<rect x="${rx}" y="${ry}" width="${rw}" height="${rh}" fill="${col}" fill-opacity="${op}" stroke="${col}" stroke-opacity="0.38" stroke-width="0.9" pointer-events="none"/>`);
      }
    });
    (openings || []).forEach(o => {
      const a = worldToSvg(o.x0_m, o.y0_m), b = worldToSvg(o.x1_m, o.y1_m);
      const rx = Math.min(a.x, b.x), ry = Math.min(a.y, b.y);
      const rw = Math.abs(b.x - a.x), rh = Math.abs(b.y - a.y);
      out.push(`<g pointer-events="none">
        <rect x="${rx}" y="${ry}" width="${rw}" height="${rh}" fill="${dark ? 'rgba(15,23,42,0.55)' : 'rgba(255,255,255,0.65)'}" stroke="#ef4444" stroke-width="1.0" stroke-dasharray="4 3"/>
        <line x1="${rx}" y1="${ry}" x2="${rx + rw}" y2="${ry + rh}" stroke="#ef4444" stroke-opacity="0.55" stroke-width="0.9"/>
        <line x1="${rx + rw}" y1="${ry}" x2="${rx}" y2="${ry + rh}" stroke="#ef4444" stroke-opacity="0.55" stroke-width="0.9"/>
      </g>`);
    });
    return out.join("");
  }

  function _drawRefBeams(beams, worldToSvg, PX_M, dark, dashed) {
    let out = [];
    const fill = dark ? "rgba(100,116,139,0.22)" : "rgba(100,116,139,0.18)";
    const stroke = dark ? "rgba(148,163,184,0.58)" : "rgba(71,85,105,0.55)";
    const dashAttr = dashed ? ' stroke-dasharray="5 3"' : "";
    (beams || []).forEach(bm => {
      const p1 = worldToSvg(bm.x1_m, bm.y1_m), p2 = worldToSvg(bm.x2_m, bm.y2_m);
      const lenPx = Math.hypot(p2.x - p1.x, p2.y - p1.y);
      if (lenPx < 2) return;
      const wPx = Math.max(4, (Number(bm.b_mm || 200) / 1000.0) * PX_M);
      const mx = 0.5 * (p1.x + p2.x), my = 0.5 * (p1.y + p2.y);
      const ang = Math.atan2(p2.y - p1.y, p2.x - p1.x) * (180.0 / Math.PI);
      out.push(`<g transform="translate(${mx},${my}) rotate(${ang})" pointer-events="none">
        <rect x="${-lenPx * 0.5}" y="${-wPx * 0.5}" width="${lenPx}" height="${wPx}" fill="${fill}" stroke="${stroke}" stroke-width="1.0"${dashAttr}/>
      </g>`);
    });
    return out.join("");
  }

  function _drawRefColumns(cols, worldToSvg, dark) {
    let out = [];
    const fill = dark ? "rgba(203,213,225,0.62)" : "rgba(51,65,85,0.58)";
    const stroke = dark ? "#e2e8f0" : "#0f172a";
    (cols || []).forEach(c => {
      const a = worldToSvg(c.x0_m, c.y0_m), b = worldToSvg(c.x1_m, c.y1_m);
      out.push(`<rect x="${Math.min(a.x, b.x)}" y="${Math.min(a.y, b.y)}" width="${Math.max(6, Math.abs(b.x - a.x))}" height="${Math.max(6, Math.abs(b.y - a.y))}" fill="${fill}" stroke="${stroke}" stroke-width="1.2" pointer-events="none"/>`);
    });
    return out.join("");
  }

  function _drawRefWalls(walls, pws, worldToSvg, PX_M, opacity) {
    let out = [];
    const op = opacity || 0.48;
    (walls || []).forEach(w => {
      const th = Number(w.thickness_mm || 0);
      if (th <= 0) return;
      const p1 = worldToSvg(w.x1_m, w.y1_m), p2 = worldToSvg(w.x2_m, w.y2_m);
      const lenPx = Math.hypot(p2.x - p1.x, p2.y - p1.y);
      if (lenPx < 2) return;
      const wPx = Math.max(4, (th / 1000.0) * PX_M * 1.1);
      const mx = 0.5 * (p1.x + p2.x), my = 0.5 * (p1.y + p2.y);
      const ang = Math.atan2(p2.y - p1.y, p2.x - p1.x) * (180.0 / Math.PI);
      const col = th >= 200 ? "#f97316" : "#22d3ee";
      out.push(`<g transform="translate(${mx},${my}) rotate(${ang})" pointer-events="none">
        <rect x="${-lenPx * 0.5}" y="${-wPx * 0.5}" width="${lenPx}" height="${wPx}" fill="${col}" fill-opacity="${op}" stroke="${col}" stroke-width="1.0"/>
      </g>`);
    });
    (pws || []).forEach(pw => {
      const p1 = worldToSvg(pw.x1_m, pw.y1_m), p2 = worldToSvg(pw.x2_m, pw.y2_m);
      const lenPx = Math.hypot(p2.x - p1.x, p2.y - p1.y);
      if (lenPx < 2) return;
      const wPx = Math.max(4, (Number(pw.thickness_mm || 100) / 1000.0) * PX_M * 1.1);
      const mx = 0.5 * (p1.x + p2.x), my = 0.5 * (p1.y + p2.y);
      const ang = Math.atan2(p2.y - p1.y, p2.x - p1.x) * (180.0 / Math.PI);
      out.push(`<g transform="translate(${mx},${my}) rotate(${ang})" pointer-events="none">
        <rect x="${-lenPx * 0.5}" y="${-wPx * 0.5}" width="${lenPx}" height="${wPx}" fill="#e879f9" fill-opacity="${op}" stroke="#f5d0fe" stroke-width="1.0"/>
      </g>`);
    });
    return out.join("");
  }

  function _drawRefStairs(stair, elev, worldToSvg) {
    let out = [];
    if (stair && stair.enabled && Array.isArray(stair.rect) && stair.rect.length >= 4) {
      const a = worldToSvg(stair.rect[0], stair.rect[1]), b = worldToSvg(stair.rect[2], stair.rect[3]);
      const rx = Math.min(a.x, b.x), ry = Math.min(a.y, b.y);
      const rw = Math.abs(b.x - a.x), rh = Math.abs(b.y - a.y);
      const stcRef = String(stair.stair_type_code || "2_ve_chu_U");
      if (stcRef === "thang_tron" || stcRef === "thang_xoan_oc") {
        const cxR = rx + rw * 0.5, cyR = ry + rh * 0.5, rR = Math.max(12, Math.min(rw, rh) * 0.48);
        out.push(`<g pointer-events="none">
          <circle cx="${cxR}" cy="${cyR}" r="${rR}" fill="rgba(245,158,11,0.16)" stroke="#f59e0b" stroke-width="1.4" stroke-dasharray="5 3"/>
          ${stcRef === "thang_xoan_oc" ? `<circle cx="${cxR}" cy="${cyR}" r="${Math.max(4, rR * 0.2)}" fill="#ec4899" fill-opacity="0.6"/>` : ""}
          <text x="${cxR}" y="${cyR + 3}" text-anchor="middle" fill="#fbbf24" font-size="7.8" font-weight="700">${stcRef === "thang_xoan_oc" ? "XOẮN" : "TRÒN"}</text>
        </g>`);
      } else {
        out.push(`<g pointer-events="none">
          <rect x="${rx}" y="${ry}" width="${rw}" height="${rh}" fill="rgba(245,158,11,0.16)" stroke="#f59e0b" stroke-width="1.3" stroke-dasharray="5 3"/>
          <text x="${rx + rw * 0.5}" y="${ry + rh * 0.5 + 3}" text-anchor="middle" fill="#fbbf24" font-size="8.0" font-weight="700">THANG</text>
        </g>`);
      }
    }
    if (elev && elev.enabled && Array.isArray(elev.rect) && elev.rect.length >= 4) {
      const a = worldToSvg(elev.rect[0], elev.rect[1]), b = worldToSvg(elev.rect[2], elev.rect[3]);
      const rx = Math.min(a.x, b.x), ry = Math.min(a.y, b.y);
      const rw = Math.abs(b.x - a.x), rh = Math.abs(b.y - a.y);
      out.push(`<g pointer-events="none">
        <rect x="${rx}" y="${ry}" width="${rw}" height="${rh}" fill="rgba(168,85,247,0.22)" stroke="#c084fc" stroke-width="1.3" stroke-dasharray="4 3"/>
        <text x="${rx + rw * 0.5}" y="${ry + rh * 0.5 + 3}" text-anchor="middle" fill="#e9d5ff" font-size="7.8" font-weight="700">TM</text>
      </g>`);
    }
    return out.join("");
  }

  function injectReferenceOverlays(svg, state, worldToSvg) {
    if (state && state.mode === "grid") return;
    if (!svg || !state || !state.sceneLayers || state.mode === "overview") return;
    const sc = state.sceneLayers;
    const dark = Boolean(state.dark);
    const PX_M = state.PX_M || 64.0;
    const m = state.mode;
    const extra = [];

    // Chỉ vẽ thêm các layer tham chiếu đang bật mà layer chính của mode chưa tự vẽ
    if (m !== "slabs" && isLayerVisible(state, "slabs")) {
      extra.push(_drawRefSlabs(sc.slabs, sc.openings, worldToSvg, dark, 0.14));
    }
    if (m === "columns" && isLayerVisible(state, "beams")) {
      extra.push(_drawRefBeams(sc.beams, worldToSvg, PX_M, dark, true));
    }
    if (m !== "walls" && isLayerVisible(state, "walls")) {
      extra.push(_drawRefWalls(sc.walls, sc.partition_walls, worldToSvg, PX_M, 0.42));
    }
    if (m !== "stairs" && isLayerVisible(state, "stairs")) {
      extra.push(_drawRefStairs(sc.stair, sc.elevator, worldToSvg));
    }
    if (!extra.length) return;
    const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
    g.setAttribute("class", "unified-ref-overlay");
    g.setAttribute("transform", `translate(${state.tx},${state.ty}) scale(${state.scale})`);
    g.setAttribute("pointer-events", "none");
    g.innerHTML = extra.join("");
    svg.appendChild(g);
  }

  function renderOverviewSVG(svg, state, worldToSvg) {
    const dark = Boolean(state.dark);
    const PX_M = state.PX_M || 64.0;
    const sc = state.sceneLayers || {};
    const parts = [];
    parts.push(`<g transform="translate(${state.tx},${state.ty}) scale(${state.scale})">`);
    if (window.CadOsnapTools) parts.push(window.CadOsnapTools.renderGridAnd3LayerDimsSVG(state, worldToSvg));
    if (isLayerVisible(state, "slabs")) parts.push(_drawRefSlabs(sc.slabs, sc.openings, worldToSvg, dark, 0.22));
    if (isLayerVisible(state, "beams")) parts.push(_drawRefBeams(sc.beams, worldToSvg, PX_M, dark, false));
    if (isLayerVisible(state, "walls")) parts.push(_drawRefWalls(sc.walls, sc.partition_walls, worldToSvg, PX_M, 0.65));
    if (isLayerVisible(state, "columns")) parts.push(_drawRefColumns(sc.columns, worldToSvg, dark));
    if (isLayerVisible(state, "stairs")) parts.push(_drawRefStairs(sc.stair, sc.elevator, worldToSvg));
    if (window.CadOsnapTools) {
      parts.push(window.CadOsnapTools.renderUserDimsSVG(state, worldToSvg));
      parts.push(window.CadOsnapTools.renderOsnapMarkerSVG(state.activeSnap, worldToSvg, dark));
    }
    parts.push(`</g>`);
    svg.innerHTML = parts.join("");
    return {
      nCols: (sc.columns || []).length,
      nBeams: (sc.beams || []).length,
      nSlabs: (sc.slabs || []).filter(p => p.active !== false).length,
      nWalls: (sc.walls || []).length + (sc.partition_walls || []).length
    };
  }

  function renderOverviewInspector(inspector, state, renderAll) {
    const sc = state.sceneLayers || {};
    const nC = (sc.columns || []).length;
    const nB = (sc.beams || []).length;
    const nS = (sc.slabs || []).filter(p => p.active !== false).length;
    const nW = (sc.walls || []).length + (sc.partition_walls || []).length;
    inspector.innerHTML = `
      <div class="ins-title">📋 Sơ bộ Hợp nhất — ${state.storyLabel}</div>
      <div class="ins-ok">🏛️ Cột: <b>${nC}</b> • 📏 Dầm/ĐK: <b>${nB}</b><br>🟦 Ô sàn: <b>${nS}</b> • 🧱 Tường: <b>${nW}</b></div>
      <div style="font-size:11px;font-weight:700;margin-top:4px;">Bật/tắt nhanh từng Layer:</div>
      <div id="ovLayerBox" style="display:flex;flex-direction:column;gap:5px;padding:6px 8px;border:1px solid var(--border);border-radius:6px;">
        ${renderLayerMenuHTML(state)}
      </div>
      <div class="ins-empty" style="margin-top:4px;">Toàn bộ các Layer dùng chung 1 nguồn tọa độ hợp nhất. Dùng <b>📐 Đo Dim (D)</b> để kiểm tra kích thước trực tiếp.</div>
    `;
    bindLayerMenuEvents(document.getElementById("ovLayerBox"), state, renderAll);
  }

  function collectCrossLayerOsnapPoints(state, pts, computeBeamRectBBox) {
    const sc = state.sceneLayers;
    if (!sc) return;
    const os = state.osnap || { end: true, mid: true, cen: true };

    function pushBox(x0, y0, x1, y1) {
      const cx = 0.5 * (x0 + x1), cy = 0.5 * (y0 + y1);
      if (os.cen) pts.push({ xM: cx, yM: cy, type: "cen", prio: 2.3 });
      if (os.end) {
        pts.push({ xM: x0, yM: y0, type: "end", prio: 2.1 });
        pts.push({ xM: x1, yM: y0, type: "end", prio: 2.1 });
        pts.push({ xM: x0, yM: y1, type: "end", prio: 2.1 });
        pts.push({ xM: x1, yM: y1, type: "end", prio: 2.1 });
      }
      if (os.mid) {
        pts.push({ xM: cx, yM: y0, type: "mid", prio: 3.1 });
        pts.push({ xM: cx, yM: y1, type: "mid", prio: 3.1 });
        pts.push({ xM: x0, yM: cy, type: "mid", prio: 3.1 });
        pts.push({ xM: x1, yM: cy, type: "mid", prio: 3.1 });
      }
    }

    if (isLayerVisible(state, "columns")) {
      (sc.columns || []).forEach(c => pushBox(c.x0_m, c.y0_m, c.x1_m, c.y1_m));
    }
    if (isLayerVisible(state, "beams")) {
      (sc.beams || []).forEach(bm => {
        const g = { x1: bm.x1_m, y1: bm.y1_m, x2: bm.x2_m, y2: bm.y2_m, halfB: Number(bm.b_mm || 200) / 2000.0 };
        if (os.end) {
          pts.push({ xM: g.x1, yM: g.y1, type: "end", prio: 2.1 });
          pts.push({ xM: g.x2, yM: g.y2, type: "end", prio: 2.1 });
          if (computeBeamRectBBox) {
            (computeBeamRectBBox(g).corners || []).forEach(cn => pts.push({ xM: cn.xM, yM: cn.yM, type: "end", prio: 2.15 }));
          }
        }
        if (os.mid) pts.push({ xM: 0.5 * (g.x1 + g.x2), yM: 0.5 * (g.y1 + g.y2), type: "mid", prio: 3.1 });
      });
    }
    if (isLayerVisible(state, "slabs")) {
      (sc.openings || []).forEach(o => pushBox(o.x0_m, o.y0_m, o.x1_m, o.y1_m));
    }
    if (isLayerVisible(state, "stairs")) {
      if (sc.stair && sc.stair.enabled && Array.isArray(sc.stair.rect)) pushBox(sc.stair.rect[0], sc.stair.rect[1], sc.stair.rect[2], sc.stair.rect[3]);
      if (sc.elevator && sc.elevator.enabled && Array.isArray(sc.elevator.rect)) pushBox(sc.elevator.rect[0], sc.elevator.rect[1], sc.elevator.rect[2], sc.elevator.rect[3]);
    }
  }

  window.StructUnifiedScene = {
    LAYER_ORDER,
    LAYER_META,
    getLayerConfig,
    isLayerVisible,
    renderLayerMenuHTML,
    drawRefBeamsSVG: _drawRefBeams,
    drawRefColumnsSVG: _drawRefColumns,
    bindLayerMenuEvents,
    injectReferenceOverlays,
    renderOverviewSVG,
    renderOverviewInspector,
    collectCrossLayerOsnapPoints
  };
})();
