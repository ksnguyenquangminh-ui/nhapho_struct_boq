"""Bảng màu giao diện, hằng thương hiệu và hàm đồng bộ nền bản vẽ (tách từ ui_theme_css.py)."""

from __future__ import annotations

import logging
from typing import Any, Dict, List

import streamlit as st

logger = logging.getLogger(__name__)
DEFAULT_THEME_KEY = "nguyengia_dark"
AUTHOR_COMPANY_LINE = "CTy TNHH Thiết Kế Và Thi Công Xây Dựng Nguyễn Gia"
AUTHOR_NAME = "Giám Đốc. Kỹ Sư Nguyễn Quang Minh"
AUTHOR_PHONE = "SĐT: 0988500255"
APP_FREE_NOTICE = "Ứng Dụng Hoàn Toàn Miễn Phí Không Thu Phí Bản Quyền"
APP_VERSION = "V1.0"
AUTHOR_SHORT_BRAND = "NGUYỄN GIA DESIGN & CONSTRUCTION"
THEME_PRESETS: Dict[str, Dict[str, str]] = {
    # --- NHÓM GIAO DIỆN TỐI (4 PHƯƠNG ÁN) ---
    "dark": {
        "label": "🌙 Tối kỹ thuật (Dark)",
        "mode": "dark",
        "app_bg": "#0e1117",
        "sidebar_bg": "#141921",
        "surface_bg": "#1b212b",
        "surface_elev": "#222a36",
        "input_bg": "#121720",
        "text_main": "#f1f5f9",
        "text_muted": "#b8c4d4",
        "border": "#2f3745",
        "border_strong": "#475569",
        "accent": "#2ea043",
        "accent_soft": "#122b1d",
        "legend_bg": "#161b22",
        "legend_text": "#e2e8f0",
        "zone_in_bg": "#132238",
        "zone_in_txt": "#dbeafe",
        "zone_auto_bg": "#1f2937",
        "zone_auto_txt": "#f1f5f9",
        "zone_mix_bg": "#122b1d",
        "zone_mix_txt": "#dcfce7",
    },
    "cad_midnight": {
        "label": "📐 Xanh đêm CAD (Blueprint)",
        "mode": "dark",
        "app_bg": "#0b1324",
        "sidebar_bg": "#101b33",
        "surface_bg": "#152340",
        "surface_elev": "#1c2e52",
        "input_bg": "#0f192f",
        "text_main": "#e6f1ff",
        "text_muted": "#9fb8d9",
        "border": "#263d66",
        "border_strong": "#3b5b92",
        "accent": "#38bdf8",
        "accent_soft": "#102a43",
        "legend_bg": "#101b33",
        "legend_text": "#e6f1ff",
        "zone_in_bg": "#122c4f",
        "zone_in_txt": "#e0f2fe",
        "zone_auto_bg": "#1a2942",
        "zone_auto_txt": "#f1f5f9",
        "zone_mix_bg": "#0f2e3a",
        "zone_mix_txt": "#d1fae5",
    },
    "nguyengia_dark": {
        "label": "🌲 Nguyễn Gia Dark (Thương hiệu)",
        "mode": "dark",
        "app_bg": "#0b1510",
        "sidebar_bg": "#102018",
        "surface_bg": "#152a1f",
        "surface_elev": "#1b3628",
        "input_bg": "#0e1c15",
        "text_main": "#ecfdf5",
        "text_muted": "#a7c4b5",
        "border": "#264d39",
        "border_strong": "#3a7054",
        "accent": "#16a34a",
        "accent_soft": "#123524",
        "legend_bg": "#102018",
        "legend_text": "#ecfdf5",
        "zone_in_bg": "#13263d",
        "zone_in_txt": "#dbeafe",
        "zone_auto_bg": "#1b2e24",
        "zone_auto_txt": "#ecfdf5",
        "zone_mix_bg": "#143824",
        "zone_mix_txt": "#dcfce7",
    },
    "obsidian_amber": {
        "label": "🖤 Đen Than & Hổ phách",
        "mode": "dark",
        "app_bg": "#141210",
        "sidebar_bg": "#1d1a16",
        "surface_bg": "#25211c",
        "surface_elev": "#302b24",
        "input_bg": "#1a1714",
        "text_main": "#f7f3ed",
        "text_muted": "#c9bfb2",
        "border": "#3f3830",
        "border_strong": "#5e5346",
        "accent": "#d97706",
        "accent_soft": "#332411",
        "legend_bg": "#1d1a16",
        "legend_text": "#f7f3ed",
        "zone_in_bg": "#1d2638",
        "zone_in_txt": "#dbeafe",
        "zone_auto_bg": "#292520",
        "zone_auto_txt": "#f7f3ed",
        "zone_mix_bg": "#1e2e20",
        "zone_mix_txt": "#dcfce7",
    },
    # --- NHÓM GIAO DIỆN SÁNG (4 PHƯƠNG ÁN - PHÂN TẦNG ĐỘ SÂU RÕ RỆT) ---
    "light": {
        "label": "☀️ Sáng tiêu chuẩn (Light)",
        "mode": "light",
        "app_bg": "#eef2f6",
        "sidebar_bg": "#f8fafc",
        "surface_bg": "#ffffff",
        "surface_elev": "#e3eaf2",
        "input_bg": "#ffffff",
        "text_main": "#0f172a",
        "text_muted": "#475569",
        "border": "#cbd5e1",
        "border_strong": "#94a3b8",
        "accent": "#2563eb",
        "accent_soft": "#dbeafe",
        "legend_bg": "#ffffff",
        "legend_text": "#0f172a",
        "zone_in_bg": "#e0edff",
        "zone_in_txt": "#1e3a8a",
        "zone_auto_bg": "#e8eef5",
        "zone_auto_txt": "#1e293b",
        "zone_mix_bg": "#dcfce7",
        "zone_mix_txt": "#14532d",
    },
    "nguyengia": {
        "label": "🌿 Xanh Nguyễn Gia (Thương hiệu)",
        "mode": "light",
        "app_bg": "#e9f1ec",
        "sidebar_bg": "#f4faf6",
        "surface_bg": "#ffffff",
        "surface_elev": "#dcebe1",
        "input_bg": "#ffffff",
        "text_main": "#0f2419",
        "text_muted": "#365243",
        "border": "#b5d2c0",
        "border_strong": "#7ea88f",
        "accent": "#0d5c2f",
        "accent_soft": "#d7efe0",
        "legend_bg": "#ffffff",
        "legend_text": "#0f2419",
        "zone_in_bg": "#dfeeff",
        "zone_in_txt": "#1e3a8a",
        "zone_auto_bg": "#e4ede7",
        "zone_auto_txt": "#1b3829",
        "zone_mix_bg": "#d8f0e1",
        "zone_mix_txt": "#0d5c2f",
    },
    "warm_paper": {
        "label": "📜 Giấy kỹ thuật ấm (Sepia)",
        "mode": "light",
        "app_bg": "#eee8db",
        "sidebar_bg": "#f8f4ec",
        "surface_bg": "#fffdf9",
        "surface_elev": "#e5dccb",
        "input_bg": "#ffffff",
        "text_main": "#29221a",
        "text_muted": "#5c4f40",
        "border": "#d2c3ad",
        "border_strong": "#ae9a7f",
        "accent": "#b45309",
        "accent_soft": "#fde68a",
        "legend_bg": "#fffdf9",
        "legend_text": "#29221a",
        "zone_in_bg": "#e2eeff",
        "zone_in_txt": "#1e3a8a",
        "zone_auto_bg": "#e9e1d2",
        "zone_auto_txt": "#3b3125",
        "zone_mix_bg": "#dff3e2",
        "zone_mix_txt": "#14532d",
    },
    "architect_teal": {
        "label": "🏗️ Xanh Kiến trúc (Teal)",
        "mode": "light",
        "app_bg": "#e7f1f3",
        "sidebar_bg": "#f3f9fa",
        "surface_bg": "#ffffff",
        "surface_elev": "#d8e9ed",
        "input_bg": "#ffffff",
        "text_main": "#0d262b",
        "text_muted": "#3a5a62",
        "border": "#b1cfd6",
        "border_strong": "#77a3ae",
        "accent": "#0f766e",
        "accent_soft": "#d5f1ee",
        "legend_bg": "#ffffff",
        "legend_text": "#0d262b",
        "zone_in_bg": "#dfeeff",
        "zone_in_txt": "#1e3a8a",
        "zone_auto_bg": "#e1ecef",
        "zone_auto_txt": "#19383f",
        "zone_mix_bg": "#d7f2ee",
        "zone_mix_txt": "#115e59",
    },
}


def get_active_theme_palette(theme_key: str | None = None) -> Dict[str, str]:
    """Trả về bản sao bảng màu đang kích hoạt (an toàn cả ngoài phiên Streamlit)."""
    if theme_key is None:
        try:
            theme_key = str(st.session_state.get("ui_theme_mode", DEFAULT_THEME_KEY))
        except Exception:
            theme_key = DEFAULT_THEME_KEY
    return dict(THEME_PRESETS.get(theme_key, THEME_PRESETS[DEFAULT_THEME_KEY]))


def is_light_theme(theme_key: str | None = None) -> bool:
    """Trả về True nếu bảng màu hiện tại thuộc nhóm Sáng (Light Mode)."""
    return get_active_theme_palette(theme_key).get("mode") == "light"


_DRAWING_BG_WIDGET_PREFIXES = (
    "plan_bg_t3_",
    "fnd_bg_sel_",
    "p2_w_bg_",
    "lt_bg_",
    "p1_ov_2d_plan_dark_",
    "p1_ov_2d_elev_dark_",
    "p3_3d_dark_bg_",
)


def sync_drawing_bg_with_theme(theme_key: str | None = None, *, force: bool = False) -> bool:
    """
    Tự động đồng bộ nền mặc định của toàn bộ bản vẽ 2D/3D (`plan_dark_bg`) mỗi khi chuyển giữa
    nhóm giao diện Sáng (Light -> nền trắng) và Tối (Dark -> nền đen CAD).
    Người dùng vẫn có thể tự đổi riêng nền 1 bản vẽ sau đó mà không bị ghi đè ngược.
    """
    cur_mode = get_active_theme_palette(theme_key).get("mode", "dark")
    want_dark = cur_mode != "light"
    try:
        prev_mode = st.session_state.get("_theme_synced_drawing_mode")
        if force or prev_mode != cur_mode or "plan_dark_bg" not in st.session_state:
            st.session_state["plan_dark_bg"] = want_dark
            st.session_state["_theme_synced_drawing_mode"] = cur_mode
            st.session_state["_theme_bg_rev"] = int(st.session_state.get("_theme_bg_rev", 0)) + 1
            for k in list(st.session_state.keys()):
                ks = str(k)
                if (
                    ks.startswith(_DRAWING_BG_WIDGET_PREFIXES)
                    or ks.startswith(("_fig_cache", "_perf_fig_cache", "_p1_layered_fig_cache"))
                    or ks.endswith("_fig_cache")
                ):
                    st.session_state.pop(k, None)
            try:
                from utils.perf_cache import clear_figure_caches

                clear_figure_caches()
            except Exception as exc:
                logger.debug("Bỏ qua làm mới bộ đệm hình vẽ khi đổi chủ đề: %s", exc)
    except Exception as exc:
        logger.debug("Bỏ qua đồng bộ nền bản vẽ ngoài phiên Streamlit: %s", exc)
    return want_dark
FONT_SCALE_PRESETS: Dict[str, str] = {
    "Nhỏ gọn (14px)": "14px",
    "Tiêu chuẩn (15px)": "15px",
    "Lớn dễ đọc (16.5px)": "16.5px",
}
_ACTION_BTN_STATUS_CSS = """
<style>
div.stElementContainer:has(.nhapho-act-marker),
div.element-container:has(.nhapho-act-marker) {
    display: none !important;
    margin: 0 !important;
    padding: 0 !important;
    height: 0 !important;
}
div.stElementContainer:has(.nhapho-act-todo) + div.stElementContainer button,
div.element-container:has(.nhapho-act-todo) + div.element-container button {
    background-color: #DC2626 !important;
    border: 1px solid #B91C1C !important;
    color: #FFFFFF !important;
    font-weight: 700 !important;
}
div.stElementContainer:has(.nhapho-act-todo) + div.stElementContainer button:hover,
div.element-container:has(.nhapho-act-todo) + div.element-container button:hover {
    background-color: #B91C1C !important;
    border-color: #991B1B !important;
    color: #FFFFFF !important;
}
div.stElementContainer:has(.nhapho-act-todo) + div.stElementContainer button p,
div.stElementContainer:has(.nhapho-act-todo) + div.stElementContainer button span,
div.element-container:has(.nhapho-act-todo) + div.element-container button p,
div.element-container:has(.nhapho-act-todo) + div.element-container button span {
    color: #FFFFFF !important;
}
div.stElementContainer:has(.nhapho-act-todo) + div.stElementContainer button:disabled,
div.element-container:has(.nhapho-act-todo) + div.element-container button:disabled {
    opacity: 0.55 !important;
    cursor: not-allowed !important;
}
div.stElementContainer:has(.nhapho-act-done) + div.stElementContainer button,
div.element-container:has(.nhapho-act-done) + div.element-container button {
    background-color: #16A34A !important;
    border: 1px solid #15803D !important;
    color: #FFFFFF !important;
    font-weight: 700 !important;
}
div.stElementContainer:has(.nhapho-act-done) + div.stElementContainer button:hover,
div.element-container:has(.nhapho-act-done) + div.element-container button:hover {
    background-color: #15803D !important;
    border-color: #166534 !important;
    color: #FFFFFF !important;
}
div.stElementContainer:has(.nhapho-act-done) + div.stElementContainer button p,
div.stElementContainer:has(.nhapho-act-done) + div.stElementContainer button span,
div.element-container:has(.nhapho-act-done) + div.element-container button p,
div.element-container:has(.nhapho-act-done) + div.element-container button span {
    color: #FFFFFF !important;
}
div.stElementContainer:has(.nhapho-act-done) + div.stElementContainer button:disabled,
div.element-container:has(.nhapho-act-done) + div.element-container button:disabled {
    background-color: #15803D !important;
    border: 1px solid #22C55E !important;
    color: #FFFFFF !important;
    opacity: 0.92 !important;
    cursor: default !important;
}
</style>
"""
