"""Trình xem Three.js WebGL 60 FPS tương tác 3D cho mô hình nhà phố."""

from __future__ import annotations

import json
import math
from typing import Any, Dict, List, Optional

import plotly.graph_objects as go

def build_interactive_3d_html(
    fig: Optional[go.Figure],
    catalog: List[Dict[str, Any]],
    dark_bg: bool = True,
    chart_height: int = 520,
    scene_payload: Optional[Dict[str, Any]] = None,
    show_status_mode: bool = True,
    controls_bottom: bool = False,
    show_xray: bool = True,
    floating_info: bool = False,
) -> str:
    """Trình xem Three.js WebGL 60 FPS — Raycaster click tức thì, xoay mượt không lag, bật/tắt lớp & góc nhìn client-side."""
    if scene_payload is None:
        max_x = max((el["bbox"][3] for el in catalog), default=4.5)
        max_y = max((el["bbox"][4] for el in catalog), default=15.0)
        max_z = max((el["bbox"][5] for el in catalog), default=13.8)
        min_z = min((el["bbox"][2] for el in catalog), default=-1.5)
        scene_payload = {
            "title": "Mô hình Kết cấu 3D (BIM-lite)",
            "ftype": "Móng",
            "first_st_name": "Tầng 1",
            "neck_h_m": 1.0,
            "max_x": round(max_x, 3),
            "max_y": round(max_y, 3),
            "max_z": round(max_z, 3),
            "min_z": round(min_z, 3),
            "front_ext": 0.0,
            "xs": [0.0, round(max_x, 3)],
            "ys": [0.0, round(max_y, 3)],
            "x_labels": ["1", "2"],
            "y_labels": ["A", "B"],
            "levels": [],
        }

    scene_json = json.dumps(scene_payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    cat_json = json.dumps(catalog, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    bg = "#0B1120" if dark_bg else "#F8FAFC"
    card_bg = "#111C33" if dark_bg else "#FFFFFF"
    border = "#1E293B" if dark_bg else "#CBD5E1"
    fg = "#F1F5F9" if dark_bg else "#0F172A"
    muted = "#94A3B8" if dark_bg else "#475569"
    accent = "#38BDF8" if dark_bg else "#0284C7"
    hl_bg = "rgba(244, 63, 94, 0.16)" if dark_bg else "rgba(225, 29, 72, 0.09)"
    dark_flag = "true" if dark_bg else "false"

    tpl = r"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8" />
<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r147/three.min.js" onerror="var s=document.createElement('script');s.src='https://cdn.jsdelivr.net/npm/three@0.147.0/build/three.min.js';s.onerror=function(){var u=document.createElement('script');u.src='https://unpkg.com/three@0.147.0/build/three.min.js';document.head.appendChild(u);};document.head.appendChild(s);"></script>
<style>
  * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
  body { margin: 0; padding: 0; background: __BG__; color: __FG__; }
  .wrap { display: flex; flex-direction: column; border: 1px solid __BORDER__; border-radius: 10px; overflow: hidden; background: __BG__; }
  .wrap.hide-status #modeBar { display: none !important; }
  .wrap.hide-xray .xray-toggle { display: none !important; }
  .wrap.floating-info #infoPanel { display: none !important; }
  #hudCard {
    display: none; position: absolute; top: 10px; left: 10px; z-index: 48;
    width: min(370px, calc(100% - 24px)); max-height: calc(100% - 56px); overflow-y: auto;
    background: __HUD_BG__; color: __FG__; border: 1.5px solid #F43F5E; border-radius: 10px;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.42); padding: 10px 12px; backdrop-filter: blur(6px);
  }
  .hud-hdr {
    display: flex; align-items: center; justify-content: space-between; gap: 8px;
    border-bottom: 1px solid __BORDER__; padding-bottom: 6px; margin-bottom: 6px;
  }
  .hud-ttl { font-size: 13px; font-weight: 700; color: __HUD_TTL__; }
  .hud-close {
    background: transparent; color: __FG__; border: 1px solid __BORDER__; border-radius: 6px;
    padding: 1px 7px; font-size: 12px; cursor: pointer;
  }
  .hud-tbl { width: 100%; border-collapse: collapse; font-size: 11.8px; }
  .hud-tbl th, .hud-tbl td { text-align: left; padding: 3px 6px; border-bottom: 1px solid __BORDER__; vertical-align: top; }
  .hud-tbl th { width: 108px; color: __MUTED__; font-weight: 600; }
  .hud-tbl tr:last-child th, .hud-tbl tr:last-child td { border-bottom: none; }
  .wrap.controls-bottom #stageWrap { order: 1; }
  .wrap.controls-bottom .hdr { order: 2; border-top: 1px solid __BORDER__; border-bottom: 1px solid __BORDER__; }
  .wrap.controls-bottom .layers { order: 3; }
  .wrap.controls-bottom #modeBar { order: 4; }
  .wrap.controls-bottom .top-bar { order: 5; }
  .wrap.controls-bottom #infoPanel { order: 6; }
  .hdr {
    display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap;
    padding: 8px 12px; background: __CARD_BG__; border-bottom: 1px solid __BORDER__;
  }
  .ttl { font-size: 13.5px; font-weight: 700; color: __FG__; }
  .views { display: flex; gap: 5px; flex-wrap: wrap; }
  .layers {
    display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
    padding: 6px 12px; background: __CARD_BG__; border-bottom: 1px solid __BORDER__; font-size: 12.2px;
  }
  .layers label { display: inline-flex; align-items: center; gap: 4px; cursor: pointer; user-select: none; color: __FG__; }
  .dot { width: 9px; height: 9px; border-radius: 2px; display: inline-block; }
  .top-bar {
    display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap;
    padding: 7px 12px; background: __CARD_BG__; border-bottom: 1px solid __BORDER__; font-size: 12.8px;
  }
  .badge { font-weight: 600; color: __ACCENT__; flex: 1 1 280px; }
  .badge.active { color: __HUD_TTL__; }
  .ctrl { display: flex; align-items: center; gap: 6px; flex: 1 1 260px; justify-content: flex-end; }
  select {
    background: __BG__; color: __FG__; border: 1px solid __BORDER__; border-radius: 6px;
    padding: 4px 8px; font-size: 12.3px; max-width: 340px; width: 100%;
  }
  button {
    background: __BG__; color: __FG__; border: 1px solid __BORDER__; border-radius: 6px;
    padding: 4px 9px; font-size: 12px; cursor: pointer; white-space: nowrap;
  }
  button:hover { border-color: __ACCENT__; color: __ACCENT__; }
  #stageWrap { position: relative; width: 100%; height: __CH__px; background: __BG__; overflow: hidden; }
  #stageCanvas { width: 100%; height: 100%; display: block; cursor: grab; touch-action: none; }
  #stageCanvas:active { cursor: grabbing; }
  .hint-pill {
    position: absolute; left: 10px; bottom: 8px; font-size: 11.5px; color: __HINT_FG__;
    background: __HINT_BG__; border: 1px solid __BORDER__; padding: 3px 8px; border-radius: 6px; pointer-events: none;
  }
  .info-panel {
    padding: 11px 14px; background: __CARD_BG__; border-top: 1px solid __BORDER__;
  }
  .info-empty { color: __MUTED__; font-size: 12.8px; padding: 3px 2px; }
  .info-title {
    font-size: 13.8px; font-weight: 700; margin: 0 0 8px 0; padding: 6px 10px;
    border-radius: 6px; background: __HL_BG__; border-left: 4px solid #F43F5E;
  }
  table.prop-tbl { width: 100%; border-collapse: collapse; font-size: 12.8px; }
  table.prop-tbl th, table.prop-tbl td {
    text-align: left; padding: 5px 10px; border-bottom: 1px solid __BORDER__; vertical-align: top;
  }
  table.prop-tbl th { width: 205px; color: __MUTED__; font-weight: 600; }
  table.prop-tbl tr:last-child th, table.prop-tbl tr:last-child td { border-bottom: none; }
  .mode-bar {
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
    gap: 8px; padding: 7px 14px; background: __CARD_BG__; border-bottom: 1px solid __BORDER__;
    font-size: 12.2px;
  }
  .mode-btns { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
  .mode-btn {
    padding: 4px 10px; border-radius: 6px; border: 1px solid __BORDER__;
    background: transparent; color: __FG__; cursor: pointer; font-size: 12px; font-weight: 600;
  }
  .mode-btn.active {
    background: __ACCENT__; color: #ffffff; border-color: __ACCENT__;
  }
  .status-legend { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; color: __MUTED__; }
  .st-pill { display: inline-flex; align-items: center; gap: 5px; font-weight: 600; }
  .st-tag { display: inline-block; padding: 2px 8px; border-radius: 999px; font-weight: 700; font-size: 11.8px; }
  .st-PASS { background: __ST_PASS_BG__; color: __ST_PASS_FG__; border: 1px solid #16A34A; }
  .st-WARN { background: __ST_WARN_BG__; color: __ST_WARN_FG__; border: 1px solid #D97706; }
  .st-FAIL { background: __ST_FAIL_BG__; color: __ST_FAIL_FG__; border: 1px solid #DC2626; }
  .st-NONE { background: rgba(100,116,139,0.20); color: __MUTED__; border: 1px solid __BORDER__; }
</style>
</head>
<body>
<div class="wrap __WRAP_CLS__">
  <div class="hdr">
    <div id="sceneTitle" class="ttl"></div>
    <div class="views">
      <button type="button" data-view="iso">🧊 Iso 3D</button>
      <button type="button" data-view="front">↔️ Mặt đứng X</button>
      <button type="button" data-view="side">↕️ Mặt đứng Y</button>
      <button type="button" data-view="top">⬇️ Mặt bằng</button>
      <button type="button" data-view="reset">🔄 Đặt lại</button>
    </div>
  </div>
  <div class="layers">
    <label><input type="checkbox" data-layer="col" checked /><span class="dot" style="background:#22D3EE"></span>Cột</label>
    <label><input type="checkbox" data-layer="neck" checked /><span class="dot" style="background:#FB7185"></span>Cổ móng</label>
    <label><input type="checkbox" data-layer="beam" checked /><span class="dot" style="background:#FACC15"></span>Dầm thân</label>
    <label><input type="checkbox" data-layer="tie" checked /><span class="dot" style="background:#F97316"></span>Giằng móng</label>
    <label><input type="checkbox" data-layer="plinth" checked /><span class="dot" style="background:#A3E635"></span>Đà kiềng</label>
    <label><input type="checkbox" data-layer="slab1" checked /><span class="dot" style="background:#14B8A6"></span>Sàn nền T1</label>
    <label><input type="checkbox" data-layer="slab" checked /><span class="dot" style="background:#3B82F6"></span>Sàn T2–Mái</label>
    <label><input type="checkbox" data-layer="balcony" checked /><span class="dot" style="background:#F59E0B"></span>Ban công</label>
    <label><input type="checkbox" data-layer="stair" checked /><span class="dot" style="background:#C084FC"></span>Cầu thang</label>
    <label><input type="checkbox" data-layer="fnd" checked /><span class="dot" style="background:#10B981"></span>Móng &amp; Cọc</label>
    <label><input type="checkbox" data-layer="levels" checked /><span class="dot" style="background:#38BDF8"></span>Cos cao độ</label>
    <label><input type="checkbox" id="chkEdges" checked />Viền cạnh CAD</label>
    <label class="xray-toggle" title="Làm trong suốt bê tông để soi lồng thép dọc, thép đai và giao cắt nút khung dầm-cột"><input type="checkbox" id="chkXrayRebar" /><span class="dot" style="background:#EF4444"></span>🦴 X-ray Lồng thép 3D</label>
  </div>
  <div id="modeBar" class="mode-bar">
    <div class="mode-btns">
      <button type="button" id="btnModeType" class="mode-btn active">🎨 Màu theo cấu kiện</button>
      <button type="button" id="btnModeStatus" class="mode-btn">🚦 Bản đồ Kiểm tra Đạt / Không đạt</button>
    </div>
    <div id="statusLegend" class="status-legend"></div>
  </div>
  <div class="top-bar">
    <div id="liveBadge" class="badge">🖱️ Click trực tiếp lên bất kỳ cấu kiện nào trên mô hình 3D để xem thông tin chi tiết</div>
    <div class="ctrl">
      <select id="elSelect"><option value="">— Chọn nhanh cấu kiện (__N_CAT__ mục) —</option></select>
      <button id="btnClear" type="button">🧹 Bỏ chọn</button>
    </div>
  </div>
  <div id="stageWrap">
    <canvas id="stageCanvas"></canvas>
    <div id="hudCard"></div>
    <div class="hint-pill">Kéo trái: Xoay 360° · Kéo phải: Di chuyển · Lăn chuột: Zoom · Click: Xem thông tin trực tiếp trên mô hình</div>
  </div>
  <div id="infoPanel" class="info-panel">
    <div class="info-empty">💡 Bấm chuột trực tiếp lên bất kỳ khối <b>Cột, Cổ móng, Dầm, Đà kiềng, Sàn Tầng 1 → Tầng Mái, Ban công, Cầu thang hoặc Móng</b> — cấu kiện phát sáng đỏ và bảng thông số bật ra ngay lập tức (không lag, không mất góc xoay).</div>
  </div>
</div>

<script>
(function() {
  const SCENE_META = __SCENE_JSON__;
  const CATALOG = __CAT_JSON__;
  const DARK_BG = __DARK_BG__;
  const BY_UID = {};
  CATALOG.forEach(el => { BY_UID[el.uid] = el; });

  document.getElementById('sceneTitle').textContent = SCENE_META.title || 'Mô hình Kết cấu 3D (BIM-lite)';

  const sel = document.getElementById('elSelect');
  const frag = document.createDocumentFragment();
  CATALOG.forEach(el => {
    const opt = document.createElement('option');
    opt.value = el.uid;
    opt.textContent = '[' + el.category + '] ' + el.name;
    frag.appendChild(opt);
  });
  sel.appendChild(frag);

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  let highlightFn = function() {};

  const FLOATING_INFO = __FLOATING_INFO__;
  const ALLOW_XRAY = __ALLOW_XRAY__;

  function renderInfo(el) {
    const badge = document.getElementById('liveBadge');
    const panel = document.getElementById('infoPanel');
    const hud = document.getElementById('hudCard');
    if (!el) {
      sel.value = '';
      badge.className = 'badge';
      badge.textContent = '🖱️ Click trực tiếp lên bất kỳ cấu kiện nào trên mô hình 3D để xem thông tin chi tiết';
      if (hud) { hud.style.display = 'none'; hud.innerHTML = ''; }
      if (panel) {
        panel.innerHTML = '<div class="info-empty">💡 Bấm chuột trực tiếp lên khối <b>Cột, Cổ móng, Dầm, Đà kiềng, Sàn Tầng 1 → Tầng Mái, Ban công, Cầu thang hoặc Móng</b> để xem bảng thông số chi tiết.</div>';
      }
      highlightFn(null);
      return;
    }
    sel.value = el.uid;
    badge.className = 'badge active';
    badge.textContent = '🔍 Đang chọn: ' + el.name + '  |  ' + el.category + '  |  ' + el.dimensions;

    const statusRows = (el.check_status && el.check_status !== 'NONE')
      ? '<tr><th>Trạng thái kiểm tra TCVN</th><td><span class="st-tag st-' + esc(el.check_status) + '">' + esc(el.status_label || el.check_status) + '</span></td></tr>' +
        '<tr><th>Cốt thép bố trí (Bước 4)</th><td><b>' + esc(el.rebar_summary || '—') + '</b></td></tr>' +
        '<tr><th>Chỉ số chịu lực / Hàm lượng</th><td>' + esc(el.check_metric || '—') + '</td></tr>'
      : '';

    if (FLOATING_INFO && hud) {
      hud.innerHTML =
        '<div class="hud-hdr"><div class="hud-ttl">📋 ' + esc(el.name) + '</div>' +
        '<button type="button" class="hud-close" id="btnHudClose">✕</button></div>' +
        '<table class="hud-tbl">' +
        '<tr><th>Loại cấu kiện</th><td>' + esc(el.category) + '</td></tr>' +
        '<tr><th>Kích thước</th><td><b>' + esc(el.dimensions) + '</b></td></tr>' +
        '<tr><th>Vị trí</th><td>' + esc(el.location) + '</td></tr>' +
        '<tr><th>Tầng / Cao độ</th><td>' + esc(el.level) + '</td></tr>' +
        '<tr><th>Vật liệu</th><td>' + esc(el.material) + '</td></tr>' +
        statusRows +
        '<tr><th>Ghi chú</th><td>' + esc(el.note) + '</td></tr>' +
        '</table>';
      hud.style.display = 'block';
      const btnClose = document.getElementById('btnHudClose');
      if (btnClose) btnClose.addEventListener('click', function(ev) { ev.stopPropagation(); renderInfo(null); });
    } else if (panel) {
      panel.innerHTML =
        '<div class="info-title">📋 Thông tin chi tiết cấu kiện: ' + esc(el.name) + '</div>' +
        '<table class="prop-tbl">' +
        '<tr><th>Tên / Ký hiệu cấu kiện</th><td><b>' + esc(el.name) + '</b></td></tr>' +
        '<tr><th>Loại cấu kiện</th><td>' + esc(el.category) + '</td></tr>' +
        '<tr><th>Kích thước hình học</th><td><b>' + esc(el.dimensions) + '</b></td></tr>' +
        '<tr><th>Vị trí lưới trục / Ô sàn</th><td>' + esc(el.location) + '</td></tr>' +
        '<tr><th>Tầng / Mặt bằng &amp; Cao độ</th><td>' + esc(el.level) + '</td></tr>' +
        '<tr><th>Vật liệu thiết kế</th><td>' + esc(el.material) + '</td></tr>' +
        statusRows +
        '<tr><th>Ghi chú kỹ thuật</th><td>' + esc(el.note) + '</td></tr>' +
        '</table>';
    }
    highlightFn(el);
  }

  sel.addEventListener('change', function() { renderInfo(BY_UID[sel.value] || null); });
  document.getElementById('btnClear').addEventListener('click', function() { renderInfo(null); });

  function startThree() {
    if (!window.THREE) {
      setTimeout(startThree, 70);
      return;
    }
    const THREE = window.THREE;
    const wrap = document.getElementById('stageWrap');
    const canvas = document.getElementById('stageCanvas');

    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: true, powerPreference: 'high-performance' });
    } catch (err) {
      document.getElementById('liveBadge').textContent = '⚠️ Trình duyệt chưa bật WebGL — vẫn có thể tra cấu kiện ở danh sách bên phải.';
      return;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setClearColor(DARK_BG ? 0x0B1120 : 0xF8FAFC, 1);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 400);

    // Ánh sáng khối rõ cạnh (Revit/SketchUp style)
    scene.add(new THREE.HemisphereLight(0xFFFFFF, DARK_BG ? 0x1E293B : 0x94A3B8, 0.72));
    const dir1 = new THREE.DirectionalLight(0xFFFFFF, 0.78);
    dir1.position.set(24, 38, 28);
    scene.add(dir1);
    const dir2 = new THREE.DirectionalLight(0xBAE6FD, 0.32);
    dir2.position.set(-22, 16, -26);
    scene.add(dir2);

    // Hệ trục BIM (x, y, z) -> Three.js right-handed (x, z, -y) để Z hướng lên trời & Mặt tiền y=0 hướng về người xem
    function toT(x, y, z) { return new THREE.Vector3(x, z, -y); }

    const layerGroups = {
      col: new THREE.Group(),
      neck: new THREE.Group(),
      beam: new THREE.Group(),
      tie: new THREE.Group(),
      plinth: new THREE.Group(),
      slab1: new THREE.Group(),
      slab: new THREE.Group(),
      balcony: new THREE.Group(),
      stair: new THREE.Group(),
      fnd: new THREE.Group(),
      levels: new THREE.Group()
    };
    Object.values(layerGroups).forEach(g => scene.add(g));

    const matDefs = {
      col:     { color: DARK_BG ? 0x22D3EE : 0x0284C7, opacity: 1.0, transparent: false },
      neck:    { color: DARK_BG ? 0xFB7185 : 0xE11D48, opacity: 1.0, transparent: false },
      beam:    { color: DARK_BG ? 0xFACC15 : 0xD97706, opacity: 1.0, transparent: false },
      tie:     { color: DARK_BG ? 0xF97316 : 0xEA580C, opacity: 1.0, transparent: false },
      plinth:  { color: DARK_BG ? 0xA3E635 : 0x65A30D, opacity: 1.0, transparent: false },
      slab1:   { color: DARK_BG ? 0x14B8A6 : 0x2DD4BF, opacity: 0.48, transparent: true },
      slab:    { color: DARK_BG ? 0x3B82F6 : 0x60A5FA, opacity: 0.42, transparent: true },
      balcony: { color: 0xF59E0B, opacity: 0.62, transparent: true },
      stair:   { color: DARK_BG ? 0xC084FC : 0x9333EA, opacity: 1.0, transparent: false },
      fnd:     { color: DARK_BG ? 0x10B981 : 0x059669, opacity: 1.0, transparent: false },
      pile:    { color: DARK_BG ? 0x94A3B8 : 0x64748B, opacity: 1.0, transparent: false }
    };

    const mats = {};
    Object.keys(matDefs).forEach(k => {
      const d = matDefs[k];
      mats[k] = new THREE.MeshLambertMaterial({
        color: d.color,
        transparent: d.transparent,
        opacity: d.opacity,
        depthWrite: !d.transparent,
        side: (k === 'stair') ? THREE.DoubleSide : THREE.FrontSide
      });
    });

    // Bộ vật liệu Bản đồ Kiểm tra (Đạt / Sát ngưỡng / Không đạt / Chưa thiết kế)
    const statusPalette = {
      PASS: { color: 0x16A34A, emissive: 0x052E16 },
      WARN: { color: 0xF59E0B, emissive: 0x451A03 },
      FAIL: { color: 0xEF4444, emissive: 0x7F1D1D },
      NONE: { color: 0x64748B, emissive: 0x000000 }
    };
    const statusMats = {};
    Object.keys(statusPalette).forEach(st => {
      const sp = statusPalette[st];
      statusMats[st + '_solid'] = new THREE.MeshLambertMaterial({
        color: sp.color,
        emissive: sp.emissive,
        transparent: (st === 'NONE'),
        opacity: (st === 'NONE') ? 0.38 : 0.96,
        depthWrite: (st !== 'NONE'),
        side: THREE.DoubleSide
      });
      statusMats[st + '_slab'] = new THREE.MeshLambertMaterial({
        color: sp.color,
        emissive: (st === 'FAIL') ? sp.emissive : 0x000000,
        transparent: true,
        opacity: (st === 'FAIL') ? 0.72 : ((st === 'WARN') ? 0.56 : 0.34),
        depthWrite: false,
        side: THREE.DoubleSide
      });
    });
    let currentColorMode = (SCENE_META.default_color_mode === 'status' && SCENE_META.status_stats && SCENE_META.status_stats.has_design) ? 'status' : 'type';
    function getMeshDisplayMat(m) {
      if (currentColorMode !== 'status') return m.userData.baseMat || getMeshDisplayMat(m) || mats.col;
      return m.userData.statusMat || statusMats.NONE_solid;
    }

    const unitBoxGeo = new THREE.BoxGeometry(1, 1, 1);
    const unitEdgeGeo = new THREE.EdgesGeometry(unitBoxGeo);
    const edgeMat = new THREE.LineBasicMaterial({
      color: DARK_BG ? 0xCBD5E1 : 0x1E293B,
      transparent: true,
      opacity: DARK_BG ? 0.28 : 0.35
    });

    const pickableMeshes = [];
    const edgeLines = [];

    function addBoxMesh(bb, mat, parentGrp, uid, groupKey, addEdge) {
      const dx = bb[3] - bb[0], dy = bb[4] - bb[1], dz = bb[5] - bb[2];
      if (dx <= 1e-4 || dy <= 1e-4 || dz <= 1e-4) return;
      const mesh = new THREE.Mesh(unitBoxGeo, mat);
      mesh.position.set(0.5 * (bb[0] + bb[3]), 0.5 * (bb[2] + bb[5]), -0.5 * (bb[1] + bb[4]));
      mesh.scale.set(dx, dz, dy);
      const _elInfo = BY_UID[uid] || {}; const _stC = _elInfo.check_status || 'NONE'; const _isSlabG = (groupKey === 'slab' || groupKey === 'slab1' || groupKey === 'balcony'); const _stM = statusMats[_stC + (_isSlabG ? '_slab' : '_solid')] || statusMats.NONE_solid; mesh.userData = { uid: uid, group: groupKey, baseMat: mat, statusMat: _stM };
      parentGrp.add(mesh);
      pickableMeshes.push(mesh);
      if (addEdge) {
        const ln = new THREE.LineSegments(unitEdgeGeo, edgeMat);
        ln.position.copy(mesh.position);
        ln.scale.copy(mesh.scale);
        parentGrp.add(ln);
        edgeLines.push(ln);
      }
    }

    const rampIndices = [0,1,2, 0,2,3, 4,6,5, 4,7,6, 0,4,5, 0,5,1, 2,6,7, 2,7,3, 0,3,7, 0,7,4, 1,5,6, 1,6,2];
    function addRampMesh(rmp, mat, parentGrp, uid, groupKey) {
      const pos = [];
      for (let k = 0; k < 8; k++) {
        pos.push(rmp.x[k], rmp.z[k], -rmp.y[k]);
      }
      const geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
      geo.setIndex(rampIndices);
      geo.computeVertexNormals();
      const mesh = new THREE.Mesh(geo, mat);
      const _elInfo = BY_UID[uid] || {}; const _stC = _elInfo.check_status || 'NONE'; const _isSlabG = (groupKey === 'slab' || groupKey === 'slab1' || groupKey === 'balcony'); const _stM = statusMats[_stC + (_isSlabG ? '_slab' : '_solid')] || statusMats.NONE_solid; mesh.userData = { uid: uid, group: groupKey, baseMat: mat, statusMat: _stM };
      parentGrp.add(mesh);
      pickableMeshes.push(mesh);
    }

    // Dựng toàn bộ cấu kiện từ danh mục BIM
    CATALOG.forEach(el => {
      const grp = layerGroups[el.group] || layerGroups.col;
      const mat = mats[el.group] || mats.col;
      const drawEdge = (el.group !== 'pile');
      if (el.ramps && el.ramps.length) {
        (el.boxes || []).forEach(b => addBoxMesh(b, mat, grp, el.uid, el.group, drawEdge));
        el.ramps.forEach(r => addRampMesh(r, mat, grp, el.uid, el.group));
      } else if (el.boxes && el.boxes.length) {
        el.boxes.forEach(b => addBoxMesh(b, mat, grp, el.uid, el.group, drawEdge));
      } else {
        addBoxMesh(el.bbox, mat, grp, el.uid, el.group, drawEdge);
      }
      if (el.piles && el.piles.length) {
        el.piles.forEach(pb => addBoxMesh(pb, mats.pile, grp, el.uid, el.group, false));
      }
    });

    // Dựng Cos cao độ tầng & Nhãn lưới trục (Sprite chữ siêu nét luôn hướng về camera)
    function makeTextSprite(text, colorHex, bgRgba, scaleW) {
      const c = document.createElement('canvas');
      const ctx = c.getContext('2d');
      const fontPx = 30;
      ctx.font = '700 ' + fontPx + 'px -apple-system, Segoe UI, sans-serif';
      const tw = Math.ceil(ctx.measureText(text).width) + 28;
      const th = fontPx + 18;
      c.width = tw;
      c.height = th;
      if (bgRgba) {
        ctx.fillStyle = bgRgba;
        ctx.beginPath();
        ctx.roundRect ? ctx.roundRect(2, 2, tw - 4, th - 4, 8) : ctx.fillRect(2, 2, tw - 4, th - 4);
        ctx.fill();
      }
      ctx.font = '700 ' + fontPx + 'px -apple-system, Segoe UI, sans-serif';
      ctx.fillStyle = colorHex;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(text, tw / 2, th / 2 + 1);
      const tex = new THREE.CanvasTexture(c);
      tex.minFilter = THREE.LinearFilter;
      const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthTest: false }));
      const aspect = tw / th;
      const hWorld = scaleW || 0.72;
      sp.scale.set(hWorld * aspect, hWorld, 1);
      return sp;
    }

    const maxX = SCENE_META.max_x || 4.5;
    const maxY = SCENE_META.max_y || 15.0;
    const frontExt = SCENE_META.front_ext || 0.0;
    const levels = SCENE_META.levels || [];
    if (levels.length) {
      const pxLbl = -Math.max(1.35, 0.30 * maxX);
      const pyLbl = -Math.max(1.0, frontExt + 0.75);
      const zMinP = Math.min.apply(null, levels.map(l => l.z));
      const zMaxP = Math.max.apply(null, levels.map(l => l.z));
      const poleMat = new THREE.LineDashedMaterial({ color: DARK_BG ? 0x38BDF8 : 0x0369A1, dashSize: 0.35, gapSize: 0.22 });
      const poleGeo = new THREE.BufferGeometry().setFromPoints([toT(pxLbl, pyLbl, zMinP), toT(pxLbl, pyLbl, zMaxP)]);
      const poleLine = new THREE.Line(poleGeo, poleMat);
      poleLine.computeLineDistances();
      layerGroups.levels.add(poleLine);

      const tickGeo = new THREE.OctahedronGeometry(0.16, 0);
      const tickMat = new THREE.MeshBasicMaterial({ color: DARK_BG ? 0x38BDF8 : 0x0284C7 });
      levels.forEach(lv => {
        const gLine = new THREE.BufferGeometry().setFromPoints([
          toT(pxLbl, pyLbl, lv.z),
          toT(0, pyLbl, lv.z),
          toT(0, 0, lv.z)
        ]);
        const ln = new THREE.Line(gLine, poleMat);
        ln.computeLineDistances();
        layerGroups.levels.add(ln);

        const dm = new THREE.Mesh(tickGeo, tickMat);
        dm.position.copy(toT(pxLbl, pyLbl, lv.z));
        layerGroups.levels.add(dm);

        const txtCol = lv.is_datum ? (DARK_BG ? '#FACC15' : '#B45309') : (lv.is_neck ? (DARK_BG ? '#FB7185' : '#BE123C') : (DARK_BG ? '#FDE047' : '#0F172A'));
        const sp = makeTextSprite(lv.label, txtCol, DARK_BG ? 'rgba(11,17,32,0.78)' : 'rgba(255,255,255,0.86)', 0.68);
        sp.position.copy(toT(pxLbl - 1.9, pyLbl, lv.z));
        layerGroups.levels.add(sp);
      });
    }

    // Nhãn trục lưới X & Y tại cốt ±0.00
    const axBg = DARK_BG ? 'rgba(15,23,42,0.65)' : 'rgba(255,255,255,0.82)';
    const axCol = DARK_BG ? '#94A3B8' : '#334155';
    (SCENE_META.xs || []).forEach((x, idx) => {
      const lbl = 'Trục ' + ((SCENE_META.x_labels || [])[idx] || (idx + 1));
      const sp = makeTextSprite(lbl, axCol, axBg, 0.52);
      sp.position.copy(toT(x, -Math.max(0.75, frontExt + 0.55), 0));
      layerGroups.levels.add(sp);
    });
    (SCENE_META.ys || []).forEach((y, idx) => {
      const lbl = 'Trục ' + ((SCENE_META.y_labels || [])[idx] || idx);
      const sp = makeTextSprite(lbl, axCol, axBg, 0.52);
      sp.position.copy(toT(maxX + 0.95, y, 0));
      layerGroups.levels.add(sp);
    });

    // Khối Highlight phát sáng đỏ (tái sử dụng 1 object duy nhất -> 0ms update, không rebuild WebGL)
    const hlGroup = new THREE.Group();
    const hlFill = new THREE.Mesh(
      unitBoxGeo,
      new THREE.MeshBasicMaterial({ color: 0xF43F5E, transparent: true, opacity: 0.42, depthTest: false })
    );
    const hlWire = new THREE.LineSegments(
      unitEdgeGeo,
      new THREE.LineBasicMaterial({ color: 0xFDA4AF, depthTest: false })
    );
    hlGroup.add(hlFill);
    hlGroup.add(hlWire);
    hlGroup.visible = false;
    scene.add(hlGroup);

    // Bộ điều khiển Camera Orbit/Pan/Zoom thuần JS (siêu nhẹ, render theo nhu cầu)
    const minZ = SCENE_META.min_z != null ? SCENE_META.min_z : -2.0;
    const maxZ = SCENE_META.max_z != null ? SCENE_META.max_z : 14.0;
    const baseTarget = toT(maxX * 0.5, maxY * 0.5, (minZ + maxZ) * 0.46);
    const diag = Math.max(8, Math.hypot(maxX + 4, maxY + 4, maxZ - minZ + 2));

    const camState = {
      target: baseTarget.clone(),
      radius: diag * 1.18,
      theta: 0.68,
      phi: 1.12
    };

    let rafId = 0;
    function renderNow() {
      rafId = 0;
      const w = wrap.clientWidth || 720;
      const h = wrap.clientHeight || 520;
      if (canvas.width !== Math.round(w * renderer.getPixelRatio()) || canvas.height !== Math.round(h * renderer.getPixelRatio())) {
        renderer.setSize(w, h, false);
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
      }
      const sinP = Math.sin(camState.phi);
      camera.position.set(
        camState.target.x + camState.radius * sinP * Math.sin(camState.theta),
        camState.target.y + camState.radius * Math.cos(camState.phi),
        camState.target.z + camState.radius * sinP * Math.cos(camState.theta)
      );
      camera.lookAt(camState.target);
      renderer.render(scene, camera);
    }
    function requestRender() {
      if (!rafId) rafId = requestAnimationFrame(renderNow);
    }

    highlightFn = function(el) {
      if (!el) {
        hlGroup.visible = false;
      } else {
        const bb = el.bbox;
        const pad = 0.04;
        hlGroup.position.set(0.5 * (bb[0] + bb[3]), 0.5 * (bb[2] + bb[5]), -0.5 * (bb[1] + bb[4]));
        hlGroup.scale.set((bb[3] - bb[0]) + pad, (bb[5] - bb[2]) + pad, (bb[4] - bb[1]) + pad);
        hlGroup.visible = true;
      }
      requestRender();
    };

    // Các nút góc nhìn nhanh
    function setPresetView(mode) {
      camState.target.copy(baseTarget);
      camState.radius = diag * 1.18;
      if (mode === 'front') { camState.theta = 0.0; camState.phi = Math.PI * 0.5; }
      else if (mode === 'side') { camState.theta = Math.PI * 0.5; camState.phi = Math.PI * 0.5; }
      else if (mode === 'top') { camState.theta = 0.0; camState.phi = 0.06; }
      else { camState.theta = 0.68; camState.phi = 1.12; }
      requestRender();
    }
    document.querySelectorAll('button[data-view]').forEach(btn => {
      btn.addEventListener('click', () => setPresetView(btn.getAttribute('data-view')));
    });

    // Bật/tắt lớp tức thì trên trình duyệt (không rerun Streamlit)
    document.querySelectorAll('input[data-layer]').forEach(chk => {
      chk.addEventListener('change', () => {
        const k = chk.getAttribute('data-layer');
        if (layerGroups[k]) layerGroups[k].visible = chk.checked;
        requestRender();
      });
    });
    document.getElementById('chkEdges').addEventListener('change', function() {
      const v = this.checked;
      edgeLines.forEach(ln => { ln.visible = v; });
      requestRender();
    });

    // Chế độ X-ray soi lồng thép 3D (dựng lười 1 lần duy nhất khi bật -> 0ms khi tắt)
    const rebarXrayGroup = new THREE.Group();
    rebarXrayGroup.visible = false;
    scene.add(rebarXrayGroup);
    let xrayBuilt = false;
    let xrayEnabled = false;
    const xrayConcreteMat = new THREE.MeshLambertMaterial({
      color: DARK_BG ? 0x94A3B8 : 0x64748B,
      transparent: true,
      opacity: 0.14,
      depthWrite: false,
      side: THREE.DoubleSide
    });

    function buildRebarXrayGeometry() {
      if (xrayBuilt) return;
      xrayBuilt = true;
      const longPts = [];
      const stirPts = [];
      const pushSeg = (arr, x1, y1, z1, x2, y2, z2) => {
        arr.push(x1, z1, -y1, x2, z2, -y2);
      };
      const parseColBarCount = (txt) => {
        const m = String(txt || '').match(/(\d+)\s*[ØΦD]/i);
        const n = m ? parseInt(m[1], 10) : 4;
        return (n >= 4 && n <= 12) ? n : 4;
      };
      const addBoxRebar = (bb, grp, rebarTxt) => {
        const x0 = bb[0], y0 = bb[1], z0 = bb[2], x1 = bb[3], y1 = bb[4], z1 = bb[5];
        const dx = x1 - x0, dy = y1 - y0, dz = z1 - z0;
        if (dx <= 0.08 || dy <= 0.08 || dz <= 0.08) return;
        const c = 0.035;
        if (grp === 'col' || grp === 'neck') {
          const ix0 = x0 + c, ix1 = x1 - c, iy0 = y0 + c, iy1 = y1 - c;
          if (ix1 <= ix0 || iy1 <= iy0) return;
          pushSeg(longPts, ix0, iy0, z0, ix0, iy0, z1);
          pushSeg(longPts, ix1, iy0, z0, ix1, iy0, z1);
          pushSeg(longPts, ix0, iy1, z0, ix0, iy1, z1);
          pushSeg(longPts, ix1, iy1, z0, ix1, iy1, z1);
          const nBarsCol = parseColBarCount(rebarTxt);
          if (nBarsCol >= 6) {
            if (dx >= dy) {
              const xm = 0.5 * (ix0 + ix1);
              pushSeg(longPts, xm, iy0, z0, xm, iy0, z1);
              pushSeg(longPts, xm, iy1, z0, xm, iy1, z1);
            } else {
              const ym = 0.5 * (iy0 + iy1);
              pushSeg(longPts, ix0, ym, z0, ix0, ym, z1);
              pushSeg(longPts, ix1, ym, z0, ix1, ym, z1);
            }
          }
          if (nBarsCol >= 8) {
            if (dx >= dy) {
              const ym = 0.5 * (iy0 + iy1);
              pushSeg(longPts, ix0, ym, z0, ix0, ym, z1);
              pushSeg(longPts, ix1, ym, z0, ix1, ym, z1);
            } else {
              const xm = 0.5 * (ix0 + ix1);
              pushSeg(longPts, xm, iy0, z0, xm, iy0, z1);
              pushSeg(longPts, xm, iy1, z0, xm, iy1, z1);
            }
          }
          const nS = Math.max(4, Math.min(14, Math.round(dz / 0.25)));
          for (let i = 0; i <= nS; i++) {
            const zc = z0 + 0.05 + (dz - 0.10) * (i / nS);
            pushSeg(stirPts, ix0, iy0, zc, ix1, iy0, zc);
            pushSeg(stirPts, ix1, iy0, zc, ix1, iy1, zc);
            pushSeg(stirPts, ix1, iy1, zc, ix0, iy1, zc);
            pushSeg(stirPts, ix0, iy1, zc, ix0, iy0, zc);
          }
        } else if (grp === 'beam' || grp === 'tie' || grp === 'plinth') {
          const alongX = dx >= dy;
          const ix0 = x0 + c, ix1 = x1 - c, iy0 = y0 + c, iy1 = y1 - c, iz0 = z0 + c, iz1 = z1 - c;
          if (ix1 <= ix0 || iy1 <= iy0 || iz1 <= iz0) return;
          const hasBeamExtra = String(rebarTxt || '').includes('+');
          if (alongX) {
            pushSeg(longPts, x0, iy0, iz0, x1, iy0, iz0);
            pushSeg(longPts, x0, iy1, iz0, x1, iy1, iz0);
            pushSeg(longPts, x0, iy0, iz1, x1, iy0, iz1);
            pushSeg(longPts, x0, iy1, iz1, x1, iy1, iz1);
            if (hasBeamExtra) {
              const ym = 0.5 * (iy0 + iy1);
              // Thanh tăng cường gối 2 đầu (L/4) lớp trên & tăng cường nhịp giữa lớp dưới
              pushSeg(longPts, x0, ym, iz1 - 0.025, x0 + 0.28 * dx, ym, iz1 - 0.025);
              pushSeg(longPts, x1 - 0.28 * dx, ym, iz1 - 0.025, x1, ym, iz1 - 0.025);
              pushSeg(longPts, x0 + 0.15 * dx, ym, iz0 + 0.025, x1 - 0.15 * dx, ym, iz0 + 0.025);
            }
            const nS = Math.max(4, Math.min(18, Math.round(dx / 0.28)));
            for (let i = 0; i <= nS; i++) {
              const xc = x0 + 0.08 + (dx - 0.16) * (i / nS);
              pushSeg(stirPts, xc, iy0, iz0, xc, iy1, iz0);
              pushSeg(stirPts, xc, iy1, iz0, xc, iy1, iz1);
              pushSeg(stirPts, xc, iy1, iz1, xc, iy0, iz1);
              pushSeg(stirPts, xc, iy0, iz1, xc, iy0, iz0);
            }
          } else {
            pushSeg(longPts, ix0, y0, iz0, ix0, y1, iz0);
            pushSeg(longPts, ix1, y0, iz0, ix1, y1, iz0);
            pushSeg(longPts, ix0, y0, iz1, ix0, y1, iz1);
            pushSeg(longPts, ix1, y0, iz1, ix1, y1, iz1);
            if (hasBeamExtra) {
              const xm = 0.5 * (ix0 + ix1);
              pushSeg(longPts, xm, y0, iz1 - 0.025, xm, y0 + 0.28 * dy, iz1 - 0.025);
              pushSeg(longPts, xm, y1 - 0.28 * dy, iz1 - 0.025, xm, y1, iz1 - 0.025);
              pushSeg(longPts, xm, y0 + 0.15 * dy, iz0 + 0.025, xm, y1 - 0.15 * dy, iz0 + 0.025);
            }
            const nS = Math.max(4, Math.min(18, Math.round(dy / 0.28)));
            for (let i = 0; i <= nS; i++) {
              const yc = y0 + 0.08 + (dy - 0.16) * (i / nS);
              pushSeg(stirPts, ix0, yc, iz0, ix1, yc, iz0);
              pushSeg(stirPts, ix1, yc, iz0, ix1, yc, iz1);
              pushSeg(stirPts, ix1, yc, iz1, ix0, yc, iz1);
              pushSeg(stirPts, ix0, yc, iz1, ix0, yc, iz0);
            }
          }
        } else if (grp === 'fnd') {
          const zMesh = z0 + Math.min(0.08, dz * 0.2);
          const nx = Math.max(3, Math.min(8, Math.round(dx / 0.25)));
          const ny = Math.max(3, Math.min(8, Math.round(dy / 0.25)));
          for (let i = 0; i <= nx; i++) {
            const xc = x0 + 0.06 + (dx - 0.12) * (i / nx);
            pushSeg(longPts, xc, y0 + 0.06, zMesh, xc, y1 - 0.06, zMesh);
          }
          for (let j = 0; j <= ny; j++) {
            const yc = y0 + 0.06 + (dy - 0.12) * (j / ny);
            pushSeg(longPts, x0 + 0.06, yc, zMesh + 0.015, x1 - 0.06, yc, zMesh + 0.015);
          }
        }
      };

      CATALOG.forEach(el => {
        if (!['col', 'neck', 'beam', 'tie', 'plinth', 'fnd'].includes(el.group)) return;
        const bxs = (el.boxes && el.boxes.length) ? el.boxes : [el.bbox];
        bxs.forEach(b => addBoxRebar(b, el.group, el.rebar_summary));
      });

      if (longPts.length) {
        const gL = new THREE.BufferGeometry();
        gL.setAttribute('position', new THREE.Float32BufferAttribute(longPts, 3));
        rebarXrayGroup.add(new THREE.LineSegments(gL, new THREE.LineBasicMaterial({ color: 0xEF4444 })));
      }
      if (stirPts.length) {
        const gS = new THREE.BufferGeometry();
        gS.setAttribute('position', new THREE.Float32BufferAttribute(stirPts, 3));
        rebarXrayGroup.add(new THREE.LineSegments(gS, new THREE.LineBasicMaterial({ color: 0x38BDF8, transparent: true, opacity: 0.78 })));
      }
    }

    function applyXrayMode(on) {
      xrayEnabled = !!on;
      if (xrayEnabled) buildRebarXrayGeometry();
      rebarXrayGroup.visible = xrayEnabled;
      pickableMeshes.forEach(m => {
        m.material = xrayEnabled ? xrayConcreteMat : getMeshDisplayMat(m);
      });
      requestRender();
    }

    const chkXray = document.getElementById('chkXrayRebar');
    if (chkXray && ALLOW_XRAY) {
      chkXray.addEventListener('change', function() { applyXrayMode(this.checked); });
    }

    const btnModeType = document.getElementById('btnModeType');
    const btnModeStatus = document.getElementById('btnModeStatus');
    const statusLegend = document.getElementById('statusLegend');
    const stStats = SCENE_META.status_stats || { pass: 0, warn: 0, fail: 0, none: 0, has_design: false };
    if (stStats.has_design) {
      statusLegend.innerHTML =
        '<span class="st-pill"><span class="dot" style="background:#16A34A"></span>Đạt: <b>' + stStats.pass + '</b></span>' +
        '<span class="st-pill"><span class="dot" style="background:#F59E0B"></span>Sát ngưỡng: <b>' + stStats.warn + '</b></span>' +
        '<span class="st-pill"><span class="dot" style="background:#EF4444"></span>Không đạt: <b>' + stStats.fail + '</b></span>' +
        '<span class="st-pill"><span class="dot" style="background:#64748B"></span>Khác: <b>' + stStats.none + '</b></span>';
    } else {
      statusLegend.innerHTML = '<span>Chạy Thiết kế Bước 4 để bật Bản đồ màu Đạt / Không đạt trực tiếp trên 3D.</span>';
      btnModeStatus.disabled = true;
      btnModeStatus.style.opacity = '0.5';
      btnModeStatus.style.cursor = 'not-allowed';
    }

    function applyColorMode(mode) {
      currentColorMode = (mode === 'status' && stStats.has_design) ? 'status' : 'type';
      btnModeType.classList.toggle('active', currentColorMode === 'type');
      btnModeStatus.classList.toggle('active', currentColorMode === 'status');
      pickableMeshes.forEach(m => {
        m.material = xrayEnabled ? xrayConcreteMat : getMeshDisplayMat(m);
      });
      requestRender();
    }
    btnModeType.addEventListener('click', () => applyColorMode('type'));
    btnModeStatus.addEventListener('click', () => applyColorMode('status'));
    if (currentColorMode === 'status') {
      applyColorMode('status');
    }

    // Xử lý kéo xoay / kéo pan / zoom / click Raycaster
    const raycaster = new THREE.Raycaster();
    const mouseNdc = new THREE.Vector2();
    let modeDrag = null;
    let lastX = 0, lastY = 0, downX = 0, downY = 0;
    let lastPickX = -999, lastPickY = -999, lastPickTime = 0, lastPickUid = null;

    let viewerActive3d = false;
    const shield3d = document.createElement('div');
    shield3d.id = 'nhapho-3d-shield';
    shield3d.style.cssText = 'position:absolute;inset:0;z-index:40;cursor:pointer;display:flex;align-items:flex-start;justify-content:flex-end;padding:10px;background:transparent;';
    shield3d.title = 'Click chuột trái để kích hoạt xoay / phóng to mô hình 3D';
    const hint3d = document.createElement('span');
    hint3d.textContent = '🖱️ Click chuột trái để xem / xoay 3D';
    hint3d.style.cssText = 'font-family:system-ui,sans-serif;font-size:12px;font-weight:600;color:#0f172a;background:rgba(255,255,255,0.92);border:1px solid rgba(148,163,184,0.7);border-radius:999px;padding:4px 12px;box-shadow:0 2px 8px rgba(0,0,0,0.16);';
    shield3d.appendChild(hint3d);

    const exit3d = document.createElement('button');
    exit3d.type = 'button';
    exit3d.textContent = '🔒 Khóa 3D (Esc)';
    exit3d.style.cssText = 'display:none;position:absolute;top:10px;right:10px;z-index:45;font-family:system-ui,sans-serif;font-size:11.5px;font-weight:600;color:#ffffff;background:rgba(37,99,235,0.92);border:none;border-radius:999px;padding:4px 11px;cursor:pointer;box-shadow:0 2px 8px rgba(0,0,0,0.22);';

    const canvasHost = canvas.parentElement || document.body;
    if (getComputedStyle(canvasHost).position === 'static') {
      canvasHost.style.position = 'relative';
    }
    canvasHost.appendChild(shield3d);
    canvasHost.appendChild(exit3d);

    function setViewer3dActive(on) {
      viewerActive3d = !!on;
      shield3d.style.display = viewerActive3d ? 'none' : 'flex';
      exit3d.style.display = viewerActive3d ? 'inline-flex' : 'none';
      canvas.style.outline = viewerActive3d ? '2px solid rgba(37,99,235,0.7)' : 'none';
    }
    shield3d.addEventListener('click', e => {
      if (e.button !== 0) return;
      e.stopPropagation();
      setViewer3dActive(true);
    });
    shield3d.addEventListener('dblclick', e => {
      e.stopPropagation();
      setViewer3dActive(true);
    });
    shield3d.addEventListener('wheel', e => {
      if (viewerActive3d) return;
      try {
        const pdoc = window.parent && window.parent.document;
        if (!pdoc) return;
        const scroller = pdoc.querySelector('section.stMain, [data-testid="stMain"], section.main, [data-testid="stAppViewContainer"]');
        if (scroller && typeof scroller.scrollBy === 'function') {
          scroller.scrollBy({ top: e.deltaY, left: e.deltaX, behavior: 'auto' });
          e.preventDefault();
        }
      } catch (_err) {}
    }, { passive: false });
    exit3d.addEventListener('click', e => {
      e.stopPropagation();
      setViewer3dActive(false);
    });
    window.addEventListener('blur', () => setViewer3dActive(false));
    window.addEventListener('keydown', e => {
      if (e.key === 'Escape') setViewer3dActive(false);
    });

    canvas.addEventListener('contextmenu', e => e.preventDefault());
    canvas.addEventListener('pointerdown', e => {
      if (!viewerActive3d) {
        if (e.button === 0) setViewer3dActive(true);
        return;
      }
      canvas.setPointerCapture(e.pointerId);
      downX = lastX = e.clientX;
      downY = lastY = e.clientY;
      modeDrag = (e.button === 2 || e.shiftKey) ? 'pan' : 'orbit';
    });

    canvas.addEventListener('pointermove', e => {
      if (!modeDrag) return;
      const dx = e.clientX - lastX;
      const dy = e.clientY - lastY;
      lastX = e.clientX;
      lastY = e.clientY;
      if (modeDrag === 'orbit') {
        camState.theta -= dx * 0.0075;
        camState.phi = Math.max(0.05, Math.min(Math.PI - 0.05, camState.phi - dy * 0.0075));
      } else {
        const panScale = camState.radius * 0.0014;
        const right = new THREE.Vector3().setFromMatrixColumn(camera.matrix, 0);
        const up = new THREE.Vector3().setFromMatrixColumn(camera.matrix, 1);
        camState.target.addScaledVector(right, -dx * panScale);
        camState.target.addScaledVector(up, dy * panScale);
      }
      requestRender();
    });

    canvas.addEventListener('pointerup', e => {
      const moved = Math.hypot(e.clientX - downX, e.clientY - downY);
      const wasLeft = (e.button === 0 && !e.shiftKey);
      modeDrag = null;
      if (wasLeft && moved <= 6) {
        const rect = canvas.getBoundingClientRect();
        mouseNdc.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
        mouseNdc.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
        raycaster.setFromCamera(mouseNdc, camera);
        const rawHits = raycaster.intersectObjects(pickableMeshes, false);
        const hitUids = [];
        const seen = {};
        for (let i = 0; i < rawHits.length; i++) {
          let obj = rawHits[i].object;
          let vis = true;
          while (obj) { if (!obj.visible) { vis = false; break; } obj = obj.parent; }
          if (!vis) continue;
          const u = rawHits[i].object.userData && rawHits[i].object.userData.uid;
          if (u && !seen[u]) { seen[u] = true; hitUids.push(u); }
        }
        if (hitUids.length) {
          const now = Date.now();
          let pickIdx = 0;
          if (Math.hypot(e.clientX - lastPickX, e.clientY - lastPickY) <= 8 && (now - lastPickTime) < 2500 && lastPickUid) {
            const curI = hitUids.indexOf(lastPickUid);
            if (curI >= 0) pickIdx = (curI + 1) % hitUids.length;
          }
          const chosenUid = hitUids[pickIdx];
          lastPickX = e.clientX; lastPickY = e.clientY; lastPickTime = now; lastPickUid = chosenUid;
          if (BY_UID[chosenUid]) renderInfo(BY_UID[chosenUid]);
        }
      }
    });

    canvas.addEventListener('wheel', e => {
      if (!viewerActive3d) return;
      e.preventDefault();
      const factor = e.deltaY > 0 ? 1.10 : 0.90;
      camState.radius = Math.max(2.5, Math.min(diag * 4.0, camState.radius * factor));
      requestRender();
    }, { passive: false });

    canvas.addEventListener('dblclick', () => setPresetView('reset'));
    window.addEventListener('resize', requestRender);
    requestRender();
  }

  startThree();
})();
</script>
</body>
</html>
"""
    wrap_cls_parts = []
    if not show_status_mode:
        wrap_cls_parts.append("hide-status")
    if controls_bottom:
        wrap_cls_parts.append("controls-bottom")
    if not show_xray:
        wrap_cls_parts.append("hide-xray")
    if floating_info:
        wrap_cls_parts.append("floating-info")
    wrap_cls = " ".join(wrap_cls_parts)
    hud_bg = "rgba(15, 23, 42, 0.93)" if dark_bg else "rgba(255, 255, 255, 0.95)"
    hud_ttl = "#FB7185" if dark_bg else "#BE123C"
    hint_bg = "rgba(11, 17, 32, 0.72)" if dark_bg else "rgba(255, 255, 255, 0.92)"
    hint_fg = "#CBD5E1" if dark_bg else "#1E293B"
    st_pass_bg = "rgba(22,163,74,0.22)" if dark_bg else "#DCFCE7"
    st_pass_fg = "#4ADE80" if dark_bg else "#166534"
    st_warn_bg = "rgba(245,158,11,0.22)" if dark_bg else "#FEF3C7"
    st_warn_fg = "#FBBF24" if dark_bg else "#92400E"
    st_fail_bg = "rgba(239,68,68,0.25)" if dark_bg else "#FEE2E2"
    st_fail_fg = "#F87171" if dark_bg else "#991B1B"

    return (
        tpl.replace("__BG__", bg)
                .replace("__HUD_BG__", hud_bg)
        .replace("__HUD_TTL__", hud_ttl)
        .replace("__HINT_BG__", hint_bg)
        .replace("__HINT_FG__", hint_fg)
        .replace("__ST_PASS_BG__", st_pass_bg)
        .replace("__ST_PASS_FG__", st_pass_fg)
        .replace("__ST_WARN_BG__", st_warn_bg)
        .replace("__ST_WARN_FG__", st_warn_fg)
        .replace("__ST_FAIL_BG__", st_fail_bg)
        .replace("__ST_FAIL_FG__", st_fail_fg)
        .replace("__FLOATING_INFO__", "true" if floating_info else "false")
        .replace("__ALLOW_XRAY__", "true" if show_xray else "false")
        .replace("__CARD_BG__", card_bg)
        .replace("__BORDER__", border)
        .replace("__FG__", fg)
        .replace("__MUTED__", muted)
        .replace("__ACCENT__", accent)
        .replace("__HL_BG__", hl_bg)
        .replace("__DARK_BG__", dark_flag)
        .replace("__CH__", str(int(chart_height)))
        .replace("__N_CAT__", str(len(catalog)))
        .replace("__SCENE_JSON__", scene_json)
        .replace("__CAT_JSON__", cat_json)
        .replace("__WRAP_CLS__", wrap_cls)
    )
