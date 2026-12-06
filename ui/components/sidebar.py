"""Thanh điều hướng quy trình 6 bước có dẫn hướng, trạng thái đồng bộ thời gian thực và chạy thử 1 chạm."""

import hashlib
import json
import logging
from pathlib import Path
from dataclasses import asdict
from typing import Any, Dict, List, Mapping, Tuple

import streamlit as st

from models.geometry_model import BuildingGeometry
from models.project_model import ProjectInfo, resolve_effective_building_grade
from models.result_model import ProjectResults
from ui.ui_helpers import render_action_button_marker
from core.workflow_state import (
    get_workflow_state,
    is_node_confirmed,
    is_step1_all_applied,
    is_step1_project_info_confirmed,
    sync_step2_to_6_gates_from_statuses,
    unlock_all_nodes_for_loaded_project,
)
from ui.workflow_ui import inject_workflow_css
from utils.project_io import (
    get_suggested_project_filename,
    is_cloud_runtime,
    list_saved_projects,
    load_project,
    load_project_file_with_meta,
    load_project_from_bytes,
    load_project_with_meta,
    save_project,
    save_project_to_path,
    serialize_project_bytes,
)
from utils.native_file_dialog import (
    build_web_save_as_button_html,
    pick_open_file_path,
    pick_save_file_path,
)

logger = logging.getLogger(__name__)

STEPS = [
    "1. Thông Số",
    "2. Tải trọng",
    "3. Tổ hợp & Phân tích Nội lực",
    "4. Thiết kế Cốt thép",
    "5. Bóc tách Khối lượng (BOQ)",
    "6. Xuất Hồ sơ Kỹ thuật",
    "Quản Lý & Nghiệm Thu",
]

STEP_SHORT_LABELS = [
    "1. Thông Số",
    "2. Tải trọng",
    "3. Nội lực",
    "4. Cốt thép",
    "5. BOQ",
    "6. Xuất HS",
    "Quản Lý & NT",
]

STEP_GUIDES: Dict[str, Dict[str, str]] = {
    STEPS[0]: {
        "goal": "Khai báo tên công trình, lưới trục X–Y, số tầng (VD: chọn 5 tầng = Tầng 1, Tầng 2, Tầng 3, Tầng 4, Tầng 5 + Tầng Mái), mặt bằng dầm–sàn (gồm Tầng Mái), cầu thang, vật liệu và địa chất.",
        "subflow": "Thông số chung & Lưới trục → Phân tầng (Tầng 1..N + Tầng Mái) → Dầm–Sàn (tới Tầng Mái) & Cột → Mô hình 3D soi cấu kiện → Áp dụng đồng bộ",
        "next_hint": "Tiếp tục đến tab Thông số đầu vào để thiết kế mô hình kết cấu công trình.",
    },
    STEPS[1]: {
        "goal": "Khai báo cấu tạo hoàn thiện sàn, tường xây trên dầm/sàn, tải đặc biệt, kiểm tra dòng truyền tải 4 cấp và tải gió.",
        "subflow": "Tĩnh/Hoạt tải & Tải đặc biệt → Tải trọng Tường → Sơ đồ Truyền tải 4 cấp → Tải trọng Gió từng tầng",
        "next_hint": "Xác nhận sai số bảo toàn truyền tải |Δ| ≈ 0 và vùng gió đúng tiêu chuẩn rồi chuyển sang Bước 3.",
    },
    STEPS[2]: {
        "goal": "Xem trước sơ đồ khung – tải trọng – bảng tổ hợp và bấm chạy giải FEM toàn bộ khung X, khung Y, dầm phụ.",
        "subflow": "Kiểm tra 3 sơ đồ xem trước → Bấm [🚀 Chạy giải Toàn bộ Công trình] → Soát biểu đồ & Kiểm chứng 6 lớp",
        "next_hint": "Khi kiểm chứng FEM 6 lớp báo ĐẠT, chuyển sang Bước 4 để tính và chọn cốt thép toàn nhà.",
    },
    STEPS[3]: {
        "goal": "Tính đồng bộ cốt thép Sàn, Dầm, Cột (2 phương), Móng (2 phương) và Cầu thang; đối chiếu hoặc tự chọn thép nếu cần.",
        "subflow": "Bấm [🚀 Chạy đồng bộ toàn bộ Thiết kế Bước 4] → Soát lần lượt Bản sàn → Dầm → Cột → Móng & Thang",
        "next_hint": "Rà soát trạng thái ĐẠT của các cấu kiện (và Lanh tô/Bể ngầm nếu cần) rồi chuyển sang Bước 5.",
    },
    STEPS[4]: {
        "goal": "Bóc tách khối lượng Đất – Bê tông – Cốt thép – Ván khuôn, khớp Bảng Số hiệu (BBS) & cắt thép cây 11.7m, xem khái toán.",
        "subflow": "Chỉnh hao hụt & đà kiềng → Bấm [🚀 Chạy Bóc tách Khối lượng] → Soát BOQ, BBS 11.7m & Khái toán",
        "next_hint": "Kiểm tra định mức m³ bê tông / kg thép trên m² sàn hợp lý rồi sang Bước 6 tải trọn bộ hồ sơ.",
    },
    STEPS[5]: {
        "goal": "Kiểm tra trạng thái đồng bộ cuối cùng và tải trọn bộ hồ sơ kỹ thuật (Excel BOQ, BBS 11.7m, Word .docx, AutoCAD .dxf).",
        "subflow": "Soát bảng hoàn tất dữ liệu → Tải từng file lẻ hoặc bấm [📦 TẢI TRỌN BỘ HỒ SƠ (.zip)]",
        "next_hint": "Hoàn tất quy trình thiết kế! Có thể chuyển sang [Quản Lý & Nghiệm Thu] để theo dõi thi công, chấm công, nghiệm thu & hợp đồng.",
    },
    STEPS[6]: {
        "goal": "Quản lý thi công thực tế: Sổ Nhật ký (Chấm nhân công + Vật tư nhập ngày), Bộ Hồ sơ Nghiệm thu nhà dân dụng (NĐ 06/2021) & Quản lý Hợp đồng (TT 02/2023).",
        "subflow": "Chọn Quản lý trực tiếp công trình mới hoặc Sau 6 bước → Nhật ký/Chấm công/Vật tư → Nghiệm thu → Hợp đồng → Xuất Word/Excel",
        "next_hint": "Mục này luôn mở khóa độc lập; có thể dùng ngay cho công trình mới hoặc đồng bộ tự động BOQ sau Bước 6.",
    },
}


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
    '[data-testid="stDataEditor"]',
    '[data-testid="stTable"]',
    '.stDataFrame',
    '.stDataEditor',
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
      tid === 'stDataEditor' ||
      tid === 'stTable' ||
      (typeof cls === 'string' && (cls.indexOf('stDataFrame') >= 0 || cls.indexOf('stDataEditor') >= 0))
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
    if (!container) return;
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


def _set_nav_step(target_step: str) -> None:
    """Callback đổi bước an toàn trước lượt render tiếp theo để đồng bộ tuyệt đối với sidebar & workflow."""
    if target_step in STEPS:
        st.session_state["nav_step"] = target_step
        try:
            get_workflow_state()["active_step"] = f"step{STEPS.index(target_step) + 1}"
        except Exception as exc:
            logger.debug("Không thể đồng bộ active_step (%s) vào workflow_state: %s", target_step, exc)
        request_scroll_to_top()


def _open_p1_subtab(tab_idx: int) -> None:
    """Callback chuyển giữa 2 tab chính của Bước 1 (0: Thông tin dự án, 1: Thông số đầu vào) và cuộn lên đầu trang."""
    st.session_state["nav_step"] = STEPS[0]
    if tab_idx == 1:
        st.session_state["_p1_force_open_input_tab"] = True
        st.session_state.pop("_p1_force_open_project_tab", None)
    else:
        st.session_state["_p1_force_open_project_tab"] = True
        st.session_state.pop("_p1_force_open_input_tab", None)
    request_scroll_to_top()


def _compute_sigs_light(info: ProjectInfo, layers: List[Any] | None) -> Tuple[str, str]:
    """Trả về (model_sig, struct_sig) khớp tuyệt đối với Bước 3, Bước 4 và Bước 6."""
    info_dict = info.to_dict()
    layer_payload = [asdict(l) if hasattr(l, "__dataclass_fields__") else str(l) for l in (layers or [])]

    raw_full = json.dumps(
        {"project": info_dict, "layers": layer_payload},
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    ).encode("utf-8")
    model_sig = hashlib.md5(raw_full).hexdigest()

    struct_dict = dict(info_dict)
    for meta_k in ("project_name", "location", "client_name", "engineer_name", "created_at"):
        struct_dict.pop(meta_k, None)
    raw_struct = json.dumps(
        {"project": struct_dict, "layers": layer_payload},
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    ).encode("utf-8")
    struct_sig = hashlib.md5(raw_struct).hexdigest()
    return model_sig, struct_sig


def _compute_stair_sig_light(sw: Any) -> str:
    payload = (
        bool(sw.enabled),
        str(getattr(sw, "stair_type_code", "2_ve_chu_U")),
        int(sw.bay_ix),
        int(sw.bay_iy),
        bool(sw.full_bay),
        str(sw.span_direction),
        int(sw.start_story_index),
        int(sw.end_story_index),
        int(sw.num_steps),
        float(sw.tread_mm),
        int(sw.waist_mm),
        float(sw.flight_width_m),
        float(sw.landing_width_m),
        int(sw.landing_beam_h_mm),
        int(getattr(sw, "flight1_steps", 12)),
        int(getattr(sw, "middle_flight_steps", 3)),
    )
    return hashlib.md5(str(payload).encode("utf-8")).hexdigest()


def get_workflow_step_statuses(state: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
    """
    Tính trạng thái đồng bộ thời gian thực cho cả 6 bước:
    state code: 'done' (✅) | 'stale' (⚠️) | 'partial' (🟡) | 'pending' (⚪)
    """
    _rid = state.get("_render_run_id") if state is st.session_state else None
    if _rid is not None and st.session_state.get("_wf_status_cache_rid") == _rid:
        _cached = st.session_state.get("_wf_status_cache_val")
        if _cached is not None:
            return _cached

    info: ProjectInfo | None = state.get("project_info")
    results: ProjectResults | None = state.get("results")
    if info is None:
        return {s: {"code": "pending", "icon": "⚪", "detail": "Chưa khởi tạo"} for s in STEPS}

    layers = state.get("slab_layers")
    if layers is None:
        from core.loads.dead_live_load import get_default_finishing_layers

        layers = get_default_finishing_layers()

    model_sig, struct_sig = _compute_sigs_light(info, layers)
    if state is st.session_state:
        st.session_state["_cur_model_sig"] = model_sig
    visited = set(state.get("_visited_steps") or ())

    # Bước 3: FEM
    has_fem = state.get("building_analysis") is not None
    p3_sig = state.get("_p3_solved_sig")
    if not has_fem:
        s3 = {"code": "pending", "icon": "⚪", "detail": "Chưa giải FEM"}
    elif p3_sig not in (None, struct_sig):
        s3 = {"code": "stale", "icon": "⚠️", "detail": "Cần giải lại FEM"}
    else:
        s3 = {"code": "done", "icon": "✅", "detail": "FEM đã đồng bộ"}

    # Bước 1 & Bước 2
    s1_ready = bool(info.stories and info.grid.x_spans_m and info.grid.y_spans_m)
    s1 = (
        {"code": "done", "icon": "✅", "detail": f"{info.num_stories} tầng • {info.total_floor_area_m2} m²"}
        if s1_ready
        else {"code": "pending", "icon": "⚪", "detail": "Chưa thiết lập"}
    )
    s2_done = (state.get("_lt_cache_report") is not None) or (s3["code"] == "done") or (STEPS[1] in visited)
    s2 = (
        {"code": "done", "icon": "✅", "detail": f"Gió vùng {info.wind_zone}"}
        if s2_done
        else {"code": "pending", "icon": "⚪", "detail": "Chưa rà tải trọng"}
    )

    # Bước 4: Thiết kế Cốt thép (4 hạng mục khi chưa bật cầu thang, 5 hạng mục khi bật cầu thang)
    total_4 = 5 if info.stairwell.enabled else 4
    if results is None:
        s4 = {"code": "pending", "icon": "⚪", "detail": f"0/{total_4} hạng mục"}
        done_4 = 0
    else:
        done_4 = sum(
            [
                1 if results.slab_results else 0,
                1 if results.beam_results else 0,
                1 if results.column_results else 0,
                1 if results.foundation_results else 0,
            ]
            + ([1 if results.stair_results else 0] if info.stairwell.enabled else [])
        )
        p4_stale = (
            (bool(results.slab_results) and state.get("p4_slab_sync_sig") not in (None, model_sig))
            or (bool(results.beam_results) and state.get("p4_beam_sync_sig") not in (None, model_sig))
            or (bool(results.column_results) and state.get("p4_col_sync_sig") not in (None, model_sig))
            or (bool(results.foundation_results) and state.get("p4_fnd_sync_sig") not in (None, model_sig))
            or (
                info.stairwell.enabled
                and bool(results.stair_results)
                and results.stair_results[0].get("_stair_sync_sig") not in (None, _compute_stair_sig_light(info.stairwell))
            )
            or (done_4 > 0 and s3["code"] == "stale")
        )
        if done_4 == 0:
            s4 = {"code": "pending", "icon": "⚪", "detail": f"Chưa tính thép (0/{total_4})"}
        elif p4_stale:
            s4 = {"code": "stale", "icon": "⚠️", "detail": f"Cũ ({done_4}/{total_4}) — cần chạy lại"}
        elif done_4 < total_4:
            s4 = {"code": "partial", "icon": "🟡", "detail": f"Mới tính {done_4}/{total_4} hạng mục"}
        else:
            s4 = {"code": "done", "icon": "✅", "detail": f"Đủ {total_4}/{total_4} hạng mục"}

    # Bước 5: BOQ & BBS
    has_boq = state.get("boq_report") is not None
    if not has_boq:
        s5 = {"code": "pending", "icon": "⚪", "detail": "Chưa bóc tách BOQ"}
    else:
        boq_stale = s3["code"] == "stale" or s4["code"] == "stale"
        if not boq_stale and results is not None and state.get("boq_sync_sig") is not None:
            from core.boq import BOQSettings
            from ui.pages.p5_boq import compute_boq_sync_sig

            boq_cfg = state.get("boq_settings") or BOQSettings()
            if state.get("boq_sync_sig") != compute_boq_sync_sig(info, results, boq_cfg):
                boq_stale = True
        if boq_stale:
            s5 = {"code": "stale", "icon": "⚠️", "detail": "BOQ cũ — cần chạy lại"}
        else:
            s5 = {"code": "done", "icon": "✅", "detail": "BOQ & BBS đã khớp"}

    # Bước 6: Xuất hồ sơ
    if s3["code"] == "done" and s4["code"] == "done" and s5["code"] == "done":
        s6 = {"code": "done", "icon": "✅", "detail": "Sẵn sàng xuất trọn bộ"}
    elif "stale" in (s3["code"], s4["code"], s5["code"]):
        s6 = {"code": "stale", "icon": "⚠️", "detail": "Có mục cần cập nhật"}
    elif s4["code"] in ("done", "partial") or s5["code"] == "done":
        s6 = {"code": "partial", "icon": "🟡", "detail": "Có thể xuất bản nháp"}
    else:
        s6 = {"code": "pending", "icon": "⚪", "detail": "Chờ hoàn tất Bước 3–5"}

    _sm_sb = getattr(info, "site_management", None)
    if _sm_sb is not None and (getattr(_sm_sb, "diary_entries", None) or getattr(_sm_sb, "acceptance_records", None)):
        _n_dk_sb = len(getattr(_sm_sb, "diary_entries", None) or [])
        _n_nt_sb = sum(1 for _a in (getattr(_sm_sb, "acceptance_records", None) or []) if getattr(_a, "status", "") == "Đạt")
        s7 = {"code": "done", "icon": "✅", "detail": f"{_n_dk_sb} ngày nhật ký • {_n_nt_sb} BB đạt"}
    elif _sm_sb is not None and getattr(_sm_sb, "mode", ""):
        s7 = {"code": "partial", "icon": "🟡", "detail": "Đang quản lý công trường"}
    else:
        s7 = {"code": "pending", "icon": "📋", "detail": "Luôn mở — Chọn quản lý mới hoặc sau 6 bước"}

    _res = {
        STEPS[0]: s1,
        STEPS[1]: s2,
        STEPS[2]: s3,
        STEPS[3]: s4,
        STEPS[4]: s5,
        STEPS[5]: s6,
        STEPS[6]: s7,
    }
    if _rid is not None:
        st.session_state["_wf_status_cache_rid"] = _rid
        st.session_state["_wf_status_cache_val"] = _res
    return _res



def _responsive_box(key: str):
    """Tạo container gắn key gốc Streamlit để CSS responsive nhận diện nhanh không cần :has()."""
    try:
        return st.container(key=key)
    except TypeError:
        return st.container()


def render_step_nav_top(selected_step: str) -> None:
    """Thanh tiến trình 6 bước có trạng thái đồng bộ + Hộp bắt đầu nhanh (Bước 1) + Chỉ dẫn quy trình."""
    visited = set(st.session_state.get("_visited_steps") or ())
    visited.add(selected_step)
    st.session_state["_visited_steps"] = visited

    statuses = get_workflow_step_statuses(st.session_state)
    done_steps = sum(1 for _s in STEPS[:6] if statuses[_s]["code"] == "done")
    cur_idx = STEPS.index(selected_step) if selected_step in STEPS else 0

    inject_workflow_css()
    unlocked_map = sync_step2_to_6_gates_from_statuses(statuses, STEPS[:6])
    unlocked_map[STEPS[6]] = True  # Quản Lý & Nghiệm Thu luôn mở khóa để vào trực tiếp công trình mới

    # 1. Thanh 6 bước thiết kế + Quản Lý & Nghiệm Thu
    cols = _responsive_box("nhapho_topnav").columns(len(STEPS), gap="small")
    for idx, (step_full, step_short) in enumerate(zip(STEPS, STEP_SHORT_LABELS)):
        is_active = step_full == selected_step
        is_unlocked = True if idx == 6 else unlocked_map.get(step_full, idx == 0)
        st_info = statuses[step_full]
        is_step_done = (
            (st_info["code"] == "done")
            if idx == 6
            else (is_step1_all_applied() if idx == 0 else is_node_confirmed(f"step{idx + 1}"))
        )
        with cols[idx]:
            if is_active:
                _tab_cls = "ng-tab-active"
                icon = "⚠️" if st_info["code"] == "stale" else "🔵"
                help_txt = f"{step_full} — {st_info['detail']}"
            elif not is_unlocked:
                _tab_cls = "ng-tab-locked"
                icon = "🔒"
                help_txt = f"{step_full} — Bị khóa: vui lòng nhấn nút Xác nhận ở bước trước đó."
            elif is_step_done and st_info["code"] != "stale":
                _tab_cls = "ng-tab-done"
                icon = "✓"
                help_txt = f"{step_full} — Đã xác nhận ({st_info['detail']})"
            else:
                _tab_cls = "ng-tab-done"
                icon = "⚠️" if st_info["code"] == "stale" else "▶"
                help_txt = f"{step_full} — {st_info['detail']}"
            st.markdown(f'<span class="{_tab_cls}" style="display:none"></span>', unsafe_allow_html=True)
            st.button(
                f"{icon} {step_short}",
                key=f"top_nav_step_{idx}",
                disabled=not is_unlocked,
                width="stretch",
                help=help_txt,
                on_click=_set_nav_step,
                args=(step_full,),
            )

    # 2. Thanh tiến độ + Thông báo kết quả chạy thử 1 chạm (nếu có)
    st.progress(
        done_steps / 6.0,
        text=f"Tiến độ thiết kế công trình: {done_steps}/6 bước thiết kế hoàn tất & đồng bộ  •  Đang ở: {selected_step}",
    )

    if st.session_state.get("_auto_test_mode"):
        _at_sum = st.session_state.get("_auto_test_summary") or {}
        _at_c1, _at_c2 = st.columns([3.2, 1.1], gap="small")
        with _at_c1:
            st.info(
                f"🧪 **Đang ở Chế độ Test tự động 6 bước** ({_at_sum.get('scenario_label', 'Mẫu 3D')}) — "
                f"ΣN_3D = {_at_sum.get('fem_3d_base_kN', 0):,.1f} kN • "
                f"BT = {_at_sum.get('concrete_m3', 0):.1f} m³ • Thép = {_at_sum.get('rebar_kg', 0):,.0f} kg • "
                f"Đã mở khóa đủ 6 bước để kiểm tra tự do."
            )
        with _at_c2:
            if st.button(
                "🔄 Tắt Test / Trở về ban đầu",
                type="primary",
                width="stretch",
                key="top_btn_exit_auto_test",
                help="Tắt chế độ Test tự động và khôi phục sạch toàn bộ ứng dụng về trạng thái trống ban đầu ở Bước 1.",
            ):
                from core.auto_test_runner import reset_auto_test_to_initial
                reset_auto_test_to_initial(st.session_state, STEPS[0])
                request_scroll_to_top()
                st.rerun()
    flash_msg = st.session_state.pop("_workflow_flash_msg", None)
    if flash_msg:
        st.success(flash_msg)

    # 3. Sổ tay Hướng dẫn sử dụng đầy đủ 6 bước (kèm Động đất/Modal) & Phạm vi áp dụng / Miễn trừ trách nhiệm
    if cur_idx == 0:
        from core.technical_scope import GUIDE_6_STEPS_MD, TECHNICAL_SCOPE_DISCLAIMER_MD

        with st.expander("📖 Hướng dẫn sử dụng chi tiết (Quy trình 6 bước 2D/3D, Động đất/Modal, Tầng hầm & QA/QC)", expanded=False):
            st.markdown(GUIDE_6_STEPS_MD)
        with st.expander("⚖️ Phạm vi áp dụng, Giả định mô hình & Miễn trừ trách nhiệm kỹ thuật", expanded=False):
            st.markdown(TECHNICAL_SCOPE_DISCLAIMER_MD)


def render_step_nav_bottom(selected_step: str) -> None:
    """Đã bỏ thanh 'Gợi ý chuyển bước' & 3 nút đáy trùng lặp trên toàn bộ Bước 1–6 (dùng thống nhất thanh Xác nhận Đỏ/Xanh)."""
    return


def render_sidebar() -> str:
    info: ProjectInfo = st.session_state.project_info

    if st.session_state.get("nav_step") not in STEPS:
        st.session_state["nav_step"] = STEPS[0]

    statuses = get_workflow_step_statuses(st.session_state)

    unlocked_map = sync_step2_to_6_gates_from_statuses(statuses, STEPS[:6])
    unlocked_map[STEPS[6]] = True  # Quản Lý & Nghiệm Thu luôn mở khóa
    # Bảo vệ: nếu bước hiện tại vừa bị khóa lại do sửa thông số ở bước trước -> đưa về Bước 1
    if not unlocked_map.get(str(st.session_state["nav_step"]), False):
        st.session_state["nav_step"] = STEPS[0]

    with st.sidebar:
        st.markdown('<div class="nhapho-sb-sep"></div>', unsafe_allow_html=True)
        st.markdown('<div class="nhapho-sb-sec">🏗️ Quy trình Thiết kế & Quản lý</div>', unsafe_allow_html=True)
        selected_step = str(st.session_state["nav_step"])
        for sb_idx, step_full in enumerate(STEPS):
            st_item = statuses[step_full]
            is_cur = step_full == selected_step
            is_unlocked = unlocked_map.get(step_full, sb_idx == 0)
            if not is_unlocked:
                sb_icon = "🔒"
                sb_help = "Bị khóa — hãy hoàn tất & xác nhận bước trước đó."
            else:
                sb_icon = "🔵" if is_cur and st_item["code"] != "stale" else st_item["icon"]
                sb_help = st_item["detail"]
            st.button(
                f"{sb_icon} {step_full}",
                key=f"sb_nav_step_{sb_idx}",
                type="primary" if is_cur else "secondary",
                disabled=not is_unlocked,
                width="stretch",
                help=sb_help,
                on_click=_set_nav_step,
                args=(step_full,),
            )

        st.markdown('<div class="nhapho-sb-sep-lg"></div>', unsafe_allow_html=True)
        st.markdown('<div class="nhapho-sb-sec">💾 Quản lý Dự án</div>', unsafe_allow_html=True)

        cloud_mode = is_cloud_runtime()
        _res_obj = st.session_state.results
        _sb_ser_key = (
            st.session_state.get("_cur_model_sig"),
            st.session_state.get("project_version", 0),
            id(_res_obj),
            len(getattr(_res_obj, "slab_results", None) or ()),
            len(getattr(_res_obj, "beam_results", None) or ()),
            len(getattr(_res_obj, "column_results", None) or ()),
            len(getattr(_res_obj, "foundation_results", None) or ()),
            len(getattr(_res_obj, "stair_results", None) or ()),
            st.session_state.get("p4_slab_sync_sig"),
            st.session_state.get("p4_beam_sync_sig"),
            st.session_state.get("p4_col_sync_sig"),
            st.session_state.get("p4_fnd_sync_sig"),
            st.session_state.get("boq_sync_sig"),
            int(get_workflow_state().get("sync_version", 0)),
        )
        if (
            st.session_state.get("_sb_proj_bytes_key") == _sb_ser_key
            and st.session_state.get("_sb_proj_bytes_val") is not None
        ):
            proj_bytes = st.session_state["_sb_proj_bytes_val"]
        else:
            proj_bytes = serialize_project_bytes(
                st.session_state.project_info,
                st.session_state.geometry,
                st.session_state.results,
            )
            st.session_state["_sb_proj_bytes_key"] = _sb_ser_key
            st.session_state["_sb_proj_bytes_val"] = proj_bytes
        p_ver_io = int(st.session_state.get("project_version", 0))
        default_save_stem = get_suggested_project_filename(st.session_state.project_info).removesuffix(".boq")
        custom_save_name = st.text_input(
            "✍️ Tên file sao lưu (.boq):",
            value=default_save_stem,
            key=f"sb_save_fname_{p_ver_io}",
            help="Tự đặt tên file sao lưu rõ ràng (ví dụ: NhaPho_5x15_AnhMinh_v1). Hệ thống tự lọc ký tự đặc biệt và tự gắn đuôi .boq.",
        )
        dl_fname = get_suggested_project_filename(st.session_state.project_info, custom_name=custom_save_name)
        st.caption(f"📄 File sẽ lưu: **`{dl_fname}`**")
        up_rev = int(st.session_state.get("_sb_up_rev", 0))

        def _apply_loaded_project(
            loaded_info: ProjectInfo,
            geom: BuildingGeometry,
            res: ProjectResults,
            label: str,
            file_path: str | None = None,
        ) -> None:
            from utils.perf_cache import evict_heavy_export_caches

            evict_heavy_export_caches(st.session_state, clear_all_project_caches=True)
            st.session_state.project_info = loaded_info
            st.session_state.geometry = geom
            st.session_state.results = res
            st.session_state.project_version = int(st.session_state.get("project_version", 0)) + 1
            st.session_state.pop("_visited_steps", None)
            unlock_all_nodes_for_loaded_project(has_results=bool(getattr(res, "beam_results", None)))
            st.session_state.pop("_workflow_flash_msg", None)
            if file_path:
                st.session_state["_sb_current_file_path"] = str(file_path)
                st.session_state["_sb_last_dir"] = str(Path(file_path).parent)
            else:
                st.session_state.pop("_sb_current_file_path", None)
            st.session_state["_sb_io_flash"] = f"Đã mở dự án: {label}"
            request_scroll_to_top()

        _sb_flash = st.session_state.pop("_sb_io_flash", None)
        if _sb_flash:
            st.success(_sb_flash)

        col1, col2 = st.columns(2, gap="small")
        if cloud_mode:
            with col1:
                st.download_button(
                    "⬇️ Lưu (.boq)",
                    data=proj_bytes,
                    file_name=dl_fname,
                    mime="application/octet-stream",
                    width="stretch",
                    type="primary",
                    help="Tải file dự án (.boq) trực tiếp về máy của bạn với đúng tên đã đặt — riêng tư, không lưu chung trên máy chủ.",
                    key="sb_cloud_dl_json",
                )
            with col2:
                if st.button("🆕 Tạo mới", width="stretch", key="sb_new_proj_cloud", help="Khởi tạo dự án nhà phố mới mặc định."):
                    _apply_loaded_project(ProjectInfo(), BuildingGeometry(), ProjectResults(), "Dự án mới mặc định")
                    st.rerun()

            st.iframe(
                build_web_save_as_button_html(proj_bytes, dl_fname, "📁 Lưu thành... (Chọn thư mục)"),
                height=54,
            )

            up_file = st.file_uploader(
                "📂 Mở dự án từ máy (.boq / .json):",
                type=["boq", "json"],
                key=f"sb_cloud_up_json_{up_rev}",
                help="Chọn file dự án .boq (hoặc file .json phiên bản cũ) đã lưu trước đó để tiếp tục thiết kế.",
            )
            if up_file is not None:
                if st.button("📥 Nạp file vừa chọn", width="stretch", type="primary", key=f"sb_cloud_load_btn_{up_rev}"):
                    try:
                        loaded_info, geom, res, _pmeta = load_project_with_meta(up_file.getvalue())
                        st.session_state["_sb_up_rev"] = up_rev + 1
                        if _pmeta.get("migrated") or _pmeta.get("is_future_version"):
                            st.session_state["_sb_migration_notice"] = _pmeta
                        _apply_loaded_project(loaded_info, geom, res, up_file.name)
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Không đọc được file dự án: {exc}")

            saved_files = list_saved_projects()
            if saved_files:
                file_map = {f.name: f for f in saved_files}
                chosen_name = st.selectbox("📋 Dự án mẫu (chỉ đọc):", list(file_map.keys()), key="sb_tpl_sel", help="Chọn 1 hồ sơ công trình nhà phố mẫu có sẵn để nạp nhanh và trải nghiệm quy trình thiết kế.")
                if st.button("Mở dự án mẫu", width="stretch", key="sb_tpl_load_btn"):
                    try:
                        loaded_info, geom, res = load_project(file_map[chosen_name])
                        _apply_loaded_project(loaded_info, geom, res, chosen_name)
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Lỗi mở dự án mẫu: {exc}")

            st.caption("🔒 **Chế độ Web riêng tư:** File dự án lưu/mở trực tiếp trên máy bạn, không chia sẻ chung với người dùng khác.")
        else:
            cur_file_str = str(st.session_state.get("_sb_current_file_path") or "").strip()
            last_dir_str = str(st.session_state.get("_sb_last_dir") or "").strip()
            if cur_file_str:
                st.caption(f"📌 Đang mở: `{Path(cur_file_str).name}` ({Path(cur_file_str).parent})")

            with col1:
                if st.button(
                    "💾 Lưu (.boq)",
                    width="stretch",
                    type="primary",
                    key="sb_local_save_quick",
                    help="Lưu nhanh vào tệp hiện tại (như Ctrl+S trong Excel/AutoCAD). Nếu chưa từng lưu, tự mở cửa sổ chọn thư mục và đặt tên file.",
                ):
                    if cur_file_str:
                        saved_path = save_project_to_path(
                            st.session_state.project_info,
                            st.session_state.geometry,
                            st.session_state.results,
                            cur_file_str,
                        )
                        st.success(f"Đã lưu nhanh: {saved_path.name}")
                    else:
                        picked = pick_save_file_path(dl_fname, initial_dir=last_dir_str or None)
                        if picked is not None:
                            saved_path = save_project_to_path(
                                st.session_state.project_info,
                                st.session_state.geometry,
                                st.session_state.results,
                                picked,
                            )
                            st.session_state["_sb_current_file_path"] = str(saved_path)
                            st.session_state["_sb_last_dir"] = str(saved_path.parent)
                            st.success(f"Đã lưu: {saved_path}")
                        else:
                            st.info("Đã hủy chọn vị trí lưu.")

            with col2:
                if st.button(
                    "📁 Lưu thành...",
                    width="stretch",
                    key="sb_local_save_as",
                    help="Mở cửa sổ Windows Explorer chọn bất kỳ ổ đĩa/thư mục và đặt tên file (.boq) giống Save As trong Excel/AutoCAD.",
                ):
                    picked = pick_save_file_path(dl_fname, initial_dir=last_dir_str or None)
                    if picked is not None:
                        saved_path = save_project_to_path(
                            st.session_state.project_info,
                            st.session_state.geometry,
                            st.session_state.results,
                            picked,
                        )
                        st.session_state["_sb_current_file_path"] = str(saved_path)
                        st.session_state["_sb_last_dir"] = str(saved_path.parent)
                        st.success(f"Đã lưu thành: {saved_path}")
                    else:
                        st.info("Đã hủy chọn vị trí lưu.")

            col3, col4 = st.columns(2, gap="small")
            with col3:
                if st.button(
                    "📂 Mở file...",
                    width="stretch",
                    key="sb_local_open_dialog",
                    help="Mở cửa sổ Windows Explorer chọn tệp dự án (.boq hoặc .json) từ bất kỳ thư mục nào trên máy.",
                ):
                    opened = pick_open_file_path(initial_dir=last_dir_str or None)
                    if opened is not None:
                        try:
                            loaded_info, geom, res, _pmeta = load_project_file_with_meta(opened)
                            if _pmeta.get("migrated") or _pmeta.get("is_future_version"):
                                st.session_state["_sb_migration_notice"] = _pmeta
                            _apply_loaded_project(loaded_info, geom, res, opened.name, file_path=str(opened))
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Lỗi mở dự án: {exc}")
            with col4:
                if st.button("🆕 Tạo mới", width="stretch", key="sb_local_new_proj", help="Khởi tạo dự án nhà phố mới mặc định."):
                    _apply_loaded_project(ProjectInfo(), BuildingGeometry(), ProjectResults(), "Dự án mới mặc định")
                    st.rerun()

            saved_files = list_saved_projects()
            if saved_files:
                file_map = {f.name: f for f in saved_files}
                chosen_name = st.selectbox("Mở nhanh trong data/projects/:", list(file_map.keys()), help="Chọn file dự án (.boq hoặc .json cũ) lưu trong thư mục dự án mặc định.")
                if st.button("Tải dự án", width="stretch", key="sb_local_load_quick", help="Mở tệp dự án đã chọn từ thư mục data/projects/."):
                    try:
                        fpath = file_map[chosen_name]
                        loaded_info, geom, res, _pmeta = load_project_file_with_meta(fpath)
                        if _pmeta.get("migrated") or _pmeta.get("is_future_version"):
                            st.session_state["_sb_migration_notice"] = _pmeta
                        _apply_loaded_project(loaded_info, geom, res, chosen_name, file_path=str(fpath))
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Lỗi mở dự án: {exc}")
            else:
                st.caption("Chưa có file dự án nào trong data/projects/.")

            with st.expander("📤 Xuất / Nhập file .boq di động", expanded=False):
                st.download_button(
                    "⬇️ Tải file .boq về máy",
                    data=proj_bytes,
                    file_name=dl_fname,
                    mime="application/octet-stream",
                    width="stretch",
                    key="sb_local_dl_json",
                )
                up_local = st.file_uploader(
                    "📂 Nhập file .boq / .json từ ngoài:",
                    type=["boq", "json"],
                    key=f"sb_local_up_json_{up_rev}",
                )
                if up_local is not None and st.button("📥 Nạp file dự án", width="stretch", key=f"sb_local_load_btn_{up_rev}"):
                    try:
                        loaded_info, geom, res, _pmeta = load_project_with_meta(up_local.getvalue())
                        st.session_state["_sb_up_rev"] = up_rev + 1
                        if _pmeta.get("migrated") or _pmeta.get("is_future_version"):
                            st.session_state["_sb_migration_notice"] = _pmeta
                        _apply_loaded_project(loaded_info, geom, res, up_local.name)
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Không đọc được file dự án: {exc}")

        _mig_notice = st.session_state.pop("_sb_migration_notice", None)
        if isinstance(_mig_notice, dict):
            if _mig_notice.get("is_future_version"):
                st.warning(
                    f"⚠️ File dự án v{_mig_notice.get('source_schema_version')} mới hơn phiên bản ứng dụng "
                    f"(v{_mig_notice.get('target_schema_version')}) — đã nạp an toàn."
                )
            elif _mig_notice.get("migrated"):
                st.info(
                    f"🔄 Đã tự động nâng cấp định dạng dự án v{_mig_notice.get('source_schema_version')} → "
                    f"v{_mig_notice.get('target_schema_version')}."
                )

        st.markdown('<div class="nhapho-sb-sep-lg"></div>', unsafe_allow_html=True)
        st.markdown('<div class="nhapho-sb-sec">🧪 Chế độ Test tự động 6 bước</div>', unsafe_allow_html=True)
        from core.auto_test_runner import (
            AUTO_TEST_SCENARIOS,
            reset_auto_test_to_initial,
            run_auto_test_6_steps,
        )
        if not st.session_state.get("_auto_test_mode"):
            _at_keys = list(AUTO_TEST_SCENARIOS.keys())
            _sel_at = st.selectbox(
                "Kịch bản Test tự động:",
                _at_keys,
                format_func=lambda k: AUTO_TEST_SCENARIOS[k],
                key="sb_auto_test_scenario",
                help="Chọn kịch bản công trình mẫu để chạy tự động toàn bộ 6 bước bằng bộ giải thật (FEM 2D+3D, thiết kế thép, BOQ/BBS 11.7m, QA/QC).",
            )
            if st.button(
                "🧪 Chạy Test tự động 6 bước",
                type="secondary",
                width="stretch",
                key="sb_btn_run_auto_test",
                help="Tự động chạy trọn vẹn Bước 1 → Bước 6 bằng bộ giải thật để kiểm chứng và trải nghiệm toàn bộ tính năng.",
            ):
                with st.spinner("Đang chạy bộ giải thật trọn quy trình 6 bước (2D + 3D + Thiết kế + BOQ/BBS + QA/QC)..."):
                    _sum = run_auto_test_6_steps(st.session_state, scenario_key=_sel_at)
                st.session_state["nav_step"] = STEPS[5]
                st.session_state["_visited_steps"] = list(STEPS)
                st.session_state["_workflow_flash_msg"] = (
                    f"✅ Đã chạy Test tự động xong trọn 6 bước ({_sum['scenario_label']}): "
                    f"{_sum['n_slabs']} sàn, {_sum['n_beams']} dầm, {_sum['n_cols']} cột, {_sum['n_fnds']} móng • "
                    f"BT {_sum['concrete_m3']:.1f} m³ • Thép {_sum['rebar_kg']:,.0f} kg ({_sum['bbs_marks']} SH). "
                    "Hãy tự do chuyển xem Bước 1 → Bước 6 hoặc bấm «Tắt Test / Trở về ban đầu»."
                )
                request_scroll_to_top()
                st.rerun()
        else:
            _at_s = st.session_state.get("_auto_test_summary") or {}
            st.success(
                f"✅ **Đang chạy chế độ Test 6 bước**\n\n"
                f"• {_at_s.get('n_beams', 0)} dầm · {_at_s.get('n_cols', 0)} cột · {_at_s.get('n_fnds', 0)} móng\n\n"
                f"• BT: {_at_s.get('concrete_m3', 0):.1f} m³ · Thép: {_at_s.get('rebar_kg', 0):,.0f} kg"
            )
            if st.button(
                "🔄 Tắt Test / Trở về ban đầu",
                type="primary",
                width="stretch",
                key="sb_btn_exit_auto_test",
                help="Xóa sạch kết quả Test và khôi phục ứng dụng về trạng thái ban đầu ở Bước 1 để tự nhập liệu.",
            ):
                reset_auto_test_to_initial(st.session_state, STEPS[0])
                request_scroll_to_top()
                st.rerun()

        from core.technical_scope import TECHNICAL_SCOPE_DISCLAIMER_MD as _SB_DISC_MD

        with st.expander("⚖️ Phạm vi áp dụng & Miễn trừ", expanded=False):
            st.markdown(_SB_DISC_MD)

        _eff_g = resolve_effective_building_grade(info)
        st.caption(
            f"**Dự án:** {info.project_name} ({info.location})\n\n"
            f"**Quy mô:** {info.num_stories} tầng ({_eff_g}) | H = {info.total_height_m} m | "
            f"{info.grid.total_width_m}×{info.grid.total_length_m} m ({info.grid.footprint_area_m2} m²)"
        )

    return selected_step
