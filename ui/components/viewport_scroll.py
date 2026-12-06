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
