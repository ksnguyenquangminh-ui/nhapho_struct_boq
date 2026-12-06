"""Tiện ích cuộn mượt lên đầu trang khi chuyển bước hoặc nạp dự án trên Streamlit."""

import streamlit as st


def request_scroll_to_top() -> None:
    """Đánh dấu cuộn khung hiển thị chính lên đầu trang ở lượt render kế tiếp."""
    st.session_state["_need_scroll_top"] = True
    st.session_state["_scroll_top_nonce"] = int(st.session_state.get("_scroll_top_nonce", 0)) + 1


def render_scroll_top_anchor() -> None:
    """Đặt điểm neo đầu trang cố định để mọi lần chuyển bước/tab cuộn chính xác lên đỉnh."""
    st.markdown('<div id="nhapho-page-top" style="height:0;margin:0;padding:0;"></div>', unsafe_allow_html=True)


def render_scroll_to_top_if_needed(with_anchor: bool = True) -> None:
    """Thực thi cuộn khung nhìn chính lên đầu trang khi người dùng vừa bấm nút Tiếp tục / chuyển bước/tab."""
    if with_anchor:
        render_scroll_top_anchor()
    if not st.session_state.pop("_need_scroll_top", False):
        return
    nonce = int(st.session_state.get("_scroll_top_nonce", 0))
    st.iframe(
        f"""<!-- nhapho-scroll-top:{nonce} -->
<script>
(function() {{
  var _nonce = {nonce};
  try{{var _fe=window.frameElement;if(_fe){{_fe.style.height='0px';_fe.style.width='0px';_fe.style.border='0';var _bx=_fe.closest('[data-testid="stElementContainer"]')||_fe.parentElement;if(_bx){{_bx.style.height='0px';_bx.style.minHeight='0px';_bx.style.margin='0';_bx.style.padding='0';_bx.style.overflow='hidden';}}}}}}catch(_e){{}}
  var userInteracted = false;
  var win = window.parent || window;
  var doc = win.document || document;

  function markUserScroll() {{ userInteracted = true; }}
  try {{
    win.addEventListener('wheel', markUserScroll, {{ passive: true, once: true }});
    win.addEventListener('touchstart', markUserScroll, {{ passive: true, once: true }});
  }} catch (e) {{}}

  function scrollTopNow(force) {{
    if (userInteracted && !force) return;
    try {{
      var selectors = [
        'section.stMain',
        '[data-testid="stMain"]',
        'section.main',
        '[data-testid="stAppViewContainer"]',
        '.stAppViewContainer',
        '.stMainBlockContainer',
        '.main'
      ];
      for (var i = 0; i < selectors.length; i++) {{
        var els = doc.querySelectorAll(selectors[i]);
        for (var j = 0; j < els.length; j++) {{
          var el = els[j];
          el.scrollTop = 0;
          if (typeof el.scrollTo === 'function') {{
            el.scrollTo({{ top: 0, left: 0, behavior: 'instant' }});
          }}
        }}
      }}
      // Quét bổ sung mọi phần tử đang bị cuộn trong vùng nội dung chính (không đụng sidebar)
      var allNodes = doc.querySelectorAll('section, div, main');
      for (var k = 0; k < allNodes.length; k++) {{
        var nd = allNodes[k];
        if (!nd || nd.scrollTop <= 0) continue;
        if (nd.closest && nd.closest('[data-testid="stSidebar"]')) continue;
        if (nd.scrollHeight > nd.clientHeight + 20) {{
          nd.scrollTop = 0;
        }}
      }}
      if (doc.documentElement) doc.documentElement.scrollTop = 0;
      if (doc.body) doc.body.scrollTop = 0;
      if (typeof win.scrollTo === 'function') {{
        win.scrollTo({{ top: 0, left: 0, behavior: 'instant' }});
      }}
      var anchor = doc.getElementById('nhapho-page-top');
      if (anchor && typeof anchor.scrollIntoView === 'function') {{
        anchor.scrollIntoView({{ behavior: 'instant', block: 'start' }});
      }}
    }} catch (e) {{}}
  }}

  scrollTopNow(true);
  if (typeof requestAnimationFrame === 'function') {{
    requestAnimationFrame(function() {{ scrollTopNow(true); }});
  }}
  setTimeout(function() {{ scrollTopNow(false); }}, 60);
  setTimeout(function() {{ scrollTopNow(false); }}, 180);
  setTimeout(function() {{ scrollTopNow(false); }}, 360);
  setTimeout(function() {{ scrollTopNow(false); }}, 600);
}})();
</script>""",
        height=1,
        width=1,
    )


def inject_click_to_activate_charts() -> None:
    """
    Khóa tương tác v3 trên TOÀN BỘ khung bản vẽ/biểu đồ (2D & 3D Plotly, Vega) và Bảng số liệu (dataframe, data_editor, table):
    - Tự phục hồi lớp phủ khi Streamlit/React hoặc @st.fragment re-render.
    - Rê chuột ngang qua hoặc lăn chuột cuộn trang KHÔNG kích hoạt khung nhìn, KHÔNG bật toolbar/tooltip.
    - Chỉ mở khóa khi nhấn CHUỘT TRÁI hoặc DOUBLE CLICK vào khung; click ngoài hoặc nhấn Esc để khóa lại.
    """

    run_id = int(st.session_state.get("_render_run_id", 0))
    html_code = (
        f"<!-- nhapho-view-click-guard-v3:{run_id} -->\n"
        + r"""<script>
(function() {
  var win = window.parent || window;
  var doc = win.document || document;
  if (!doc || !doc.head || !doc.body) return;

  var TARGET_SELECTOR = [
    '[data-testid="stPlotlyChart"]',
    '.stPlotlyChart',
    '[data-testid="stDataFrame"]',
    '[data-testid="stTable"]',
    '.stDataFrame',
    '[data-testid="stVegaLiteChart"]',
    '[data-testid="stArrowVegaLiteChart"]'
  ].join(', ');

  var STYLE_ID = 'nhapho-view-guard-style-v3';
  ['nhapho-chart-guard-style', 'nhapho-view-guard-style-v2'].forEach(function(oid) {
    var old = doc.getElementById(oid);
    if (old) old.remove();
  });

  if (!doc.getElementById(STYLE_ID)) {
    var stEl = doc.createElement('style');
    stEl.id = STYLE_ID;
    stEl.textContent = [
      '.nhapho-view-guarded { position: relative !important; }',
      '.nhapho-view-locked * { pointer-events: none !important; }',
      '.nhapho-view-locked > .nhapho-view-shield { pointer-events: auto !important; }',
      '.nhapho-view-locked .modebar, .nhapho-view-locked .modebar-container, .nhapho-view-locked [data-testid="stElementToolbar"], .nhapho-host-locked [data-testid="stElementToolbar"] { opacity: 0 !important; visibility: hidden !important; pointer-events: none !important; }',
      '.nhapho-view-shield {',
      '  position: absolute !important; inset: 0 !important; z-index: 999 !important; cursor: pointer !important;',
      '  background: transparent; border: 1px solid transparent; border-radius: 8px;',
      '  transition: background-color 0.14s ease, border-color 0.14s ease;',
      '  display: flex !important; align-items: flex-start; justify-content: flex-end; padding: 6px 8px;',
      '}',
      '.nhapho-view-shield:hover {',
      '  background: rgba(59, 130, 246, 0.05); border-color: rgba(59, 130, 246, 0.50);',
      '}',
      '.nhapho-view-hint {',
      '  font-family: system-ui, -apple-system, sans-serif; font-size: 11px; font-weight: 600;',
      '  color: #f8fafc; background: rgba(15, 23, 42, 0.82); border: 1px solid rgba(148, 163, 184, 0.55);',
      '  border-radius: 999px; padding: 2px 9px; box-shadow: 0 2px 6px rgba(0, 0, 0, 0.25);',
      '  opacity: 0.62; transition: opacity 0.14s ease; pointer-events: none !important; user-select: none;',
      '}',
      '.nhapho-view-shield:hover .nhapho-view-hint { opacity: 1; }',
      '.nhapho-view-active {',
      '  outline: 2px solid rgba(59, 130, 246, 0.82) !important; border-radius: 8px;',
      '}',
      '.nhapho-view-active > .nhapho-view-shield { display: none !important; }',
      '.nhapho-view-exit {',
      '  display: none; position: absolute !important; top: 6px; left: 8px; z-index: 1000 !important;',
      '  font-family: system-ui, -apple-system, sans-serif; font-size: 11px; font-weight: 600;',
      '  color: #ffffff; background: rgba(37, 99, 235, 0.94); border: 1px solid rgba(255, 255, 255, 0.28);',
      '  border-radius: 999px; padding: 2px 9px; cursor: pointer; box-shadow: 0 2px 8px rgba(0, 0, 0, 0.30);',
      '}',
      '.nhapho-view-active > .nhapho-view-exit { display: inline-flex !important; align-items: center; gap: 4px; pointer-events: auto !important; }'
    ].join(' ');
    doc.head.appendChild(stEl);
  }

  function setHostLocked(el, locked) {
    if (!el || !el.closest) return;
    var host = el.closest('[data-testid="stElementContainer"]');
    if (!host) return;
    if (locked) host.classList.add('nhapho-host-locked');
    else host.classList.remove('nhapho-host-locked');
  }

  function lockElement(el) {
    if (!el) return;
    el.classList.remove('nhapho-view-active');
    el.classList.add('nhapho-view-locked');
    setHostLocked(el, true);
  }

  function unlockElement(el) {
    if (!el) return;
    deactivateAll(el);
    el.classList.remove('nhapho-view-locked');
    el.classList.add('nhapho-view-active');
    setHostLocked(el, false);
  }

  function deactivateAll(exceptEl) {
    var actives = doc.querySelectorAll('.nhapho-view-active');
    for (var i = 0; i < actives.length; i++) {
      if (actives[i] !== exceptEl) {
        lockElement(actives[i]);
      }
    }
  }

  function isTableElement(el) {
    var tid = el.getAttribute('data-testid') || '';
    var cls = el.className || '';
    return (
      tid === 'stDataFrame' ||
      tid === 'stTable' ||
      (typeof cls === 'string' && cls.indexOf('stDataFrame') >= 0)
    );
  }

  function isEditableGrid(el) {
    if (!el) return false;
    var tid = el.getAttribute ? (el.getAttribute('data-testid') || '') : '';
    var cls = el.className || '';
    return (
      tid === 'stDataEditor' ||
      (typeof cls === 'string' && cls.indexOf('stDataEditor') >= 0) ||
      !!(el.closest && el.closest('[data-testid="stDataEditor"], .stDataEditor'))
    );
  }

  function findDirectChild(el, clsName) {
    var ch = el.children || [];
    for (var i = 0; i < ch.length; i++) {
      if (ch[i].classList && ch[i].classList.contains(clsName)) return ch[i];
    }
    return null;
  }

  function guardElement(container) {
    if (!container || isEditableGrid(container)) return;
    if (container.parentElement && container.parentElement.closest && container.parentElement.closest(TARGET_SELECTOR)) {
      return;
    }
    var existingShield = findDirectChild(container, 'nhapho-view-shield');
    if (existingShield) {
      if (!container.classList.contains('nhapho-view-active') && !container.classList.contains('nhapho-view-locked')) {
        lockElement(container);
      }
      return;
    }

    container.classList.add('nhapho-view-guarded');
    var wasActive = container.classList.contains('nhapho-view-active');
    if (!wasActive) lockElement(container);

    var shield = doc.createElement('div');
    shield.className = 'nhapho-view-shield';
    var isTbl = isTableElement(container);
    shield.title = isTbl
      ? 'Nhấn chuột trái hoặc double-click để xem / lướt bảng số liệu'
      : 'Nhấn chuột trái hoặc double-click để kích hoạt chế độ xem bản vẽ';

    var hint = doc.createElement('span');
    hint.className = 'nhapho-view-hint';
    hint.textContent = isTbl ? '🖱️ Click để mở bảng' : '🖱️ Click để xem bản vẽ';
    shield.appendChild(hint);

    shield.addEventListener('click', function(ev) {
      if (ev.button !== 0) return;
      ev.stopPropagation();
      unlockElement(container);
    });
    shield.addEventListener('dblclick', function(ev) {
      ev.stopPropagation();
      unlockElement(container);
    });

    var exitBtn = findDirectChild(container, 'nhapho-view-exit');
    if (!exitBtn) {
      exitBtn = doc.createElement('button');
      exitBtn.type = 'button';
      exitBtn.className = 'nhapho-view-exit';
      exitBtn.textContent = '🔒 Khóa lại (Esc)';
      exitBtn.addEventListener('click', function(ev) {
        ev.stopPropagation();
        lockElement(container);
      });
      container.appendChild(exitBtn);
    }

    container.appendChild(shield);
  }

  function scanAllTargets() {
    var list = doc.querySelectorAll(TARGET_SELECTOR);
    for (var i = 0; i < list.length; i++) {
      guardElement(list[i]);
    }
  }

  win.__nhaphoScanViewGuardV3 = scanAllTargets;
  if (!win.__nhaphoViewGuardV3Bound) {
    win.__nhaphoViewGuardV3Bound = true;
    doc.addEventListener('mousedown', function(ev) {
      var t = ev.target;
      if (!t || !t.closest) {
        deactivateAll(null);
        return;
      }
      if (
        t.closest('.nhapho-view-active') ||
        t.closest('#portal') ||
        t.closest('.gdg-portal') ||
        t.closest('[role="listbox"]') ||
        t.closest('[role="menu"]') ||
        t.closest('[role="dialog"]') ||
        t.closest('[data-baseweb="popover"]') ||
        t.closest('[data-baseweb="menu"]') ||
        t.closest('[data-testid="stElementToolbar"]') ||
        t.closest('.modebar')
      ) {
        return;
      }
      deactivateAll(null);
    }, true);

    doc.addEventListener('keydown', function(ev) {
      if (ev.key === 'Escape') {
        deactivateAll(null);
      }
    }, true);

    var obs = new MutationObserver(function() {
      if (win.__nhaphoScanViewGuardV3) win.__nhaphoScanViewGuardV3();
    });
    obs.observe(doc.body, { childList: true, subtree: true });
    win.setInterval(function() {
      if (win.__nhaphoScanViewGuardV3) win.__nhaphoScanViewGuardV3();
    }, 350);
  }
  try{var _fe=window.frameElement;if(_fe){_fe.style.height='0px';_fe.style.width='0px';_fe.style.border='0';var _bx=_fe.closest('[data-testid="stElementContainer"]')||_fe.parentElement;if(_bx){_bx.style.height='0px';_bx.style.minHeight='0px';_bx.style.margin='0';_bx.style.padding='0';_bx.style.overflow='hidden';}}}catch(_e){}
  scanAllTargets();
})();
</script>"""
    )
    st.iframe(html_code, height=1, width=1)
