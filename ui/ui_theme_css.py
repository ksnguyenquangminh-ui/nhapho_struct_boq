"""Quản lý giao diện, CSS responsive, logo thương hiệu & sidebar tùy chỉnh chủ đề."""

import base64
import logging
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Tuple
import streamlit as st
from functools import wraps as _nhapho_wraps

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



def find_company_logo_path(project_root: Path | None = None) -> Path | None:
    """Tự động tìm file ảnh Logo Nguyễn Gia trong thư mục assets/ hoặc thư mục gốc dự án."""
    root = project_root or Path(__file__).resolve().parent.parent
    candidates = [
        root / "assets" / "LO GO NGUYEN GIA 2025.jpg",
        root / "assets" / "LO GO NGUYEN GIA 2025.png",
        root / "assets" / "logo_nguyen_gia.jpg",
        root / "assets" / "logo_nguyen_gia.png",
        root / "assets" / "logo.jpg",
        root / "assets" / "logo.png",
        root / "LO GO NGUYEN GIA 2025.jpg",
        root / "LO GO NGUYEN GIA 2025.png",
        root / "logo_nguyen_gia.jpg",
        root / "logo_nguyen_gia.png",
    ]
    for p in candidates:
        if p.is_file():
            return p
    return None


@lru_cache(maxsize=2)
def _fallback_logo_svg_data_uri() -> str:
    """SVG dự phòng siêu nhẹ mô phỏng logo NG xanh lá đậm + 3 tầng sàn đỏ + mũ kỹ sư + chữ NGUYỄN GIA."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 220 270">'
        '<rect width="220" height="270" rx="14" fill="#ffffff"/>'
        '<path d="M35 20 H148 V40 H78 L126 168 L156 105 H132 V86 H182 V205 H35 Z" '
        'fill="#0d5c2f" stroke="#083d1f" stroke-width="3"/>'
        '<polygon points="56,78 56,184 106,184" fill="#ffffff" stroke="#083d1f" stroke-width="2"/>'
        '<path d="M126 60 A20 20 0 0 1 166 60 Z" fill="#ffffff" stroke="#dc2626" stroke-width="3"/>'
        '<rect x="112" y="67" width="66" height="5" fill="#dc2626"/>'
        '<rect x="112" y="75" width="66" height="5" fill="#dc2626"/>'
        '<rect x="112" y="83" width="66" height="5" fill="#dc2626"/>'
        '<text x="110" y="246" text-anchor="middle" font-family="Arial,sans-serif" '
        'font-weight="900" font-size="29" fill="#dc2626" stroke="#eab308" stroke-width="0.9">'
        "NGUYỄN GIA</text>"
        "</svg>"
    )
    b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}"


@lru_cache(maxsize=8)
def _encode_logo_file_cached(path_str: str, mtime_ns: int, max_side_px: int = 180) -> str:
    """
    Thu nhỏ ảnh Logo về tối đa 180px (~5-8 KB) trước khi mã hóa Base64 để tránh đẩy
    hàng MB qua WebSocket mỗi lần chuyển trang hoặc rerun.
    """
    p = Path(path_str)
    try:
        from PIL import Image

        with Image.open(p) as im:
            im.thumbnail((max_side_px, max_side_px))
            buf = BytesIO()
            if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
                im.save(buf, format="PNG", optimize=True)
                mime = "image/png"
            else:
                im.convert("RGB").save(buf, format="JPEG", quality=84, optimize=True)
                mime = "image/jpeg"
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return f"data:{mime};base64,{b64}"
    except Exception:
        ext = p.suffix.lower()
        mime = "image/png" if ext == ".png" else ("image/webp" if ext == ".webp" else "image/jpeg")
        b64 = base64.b64encode(p.read_bytes()).decode("ascii")
        return f"data:{mime};base64,{b64}"


def get_logo_data_uri(project_root: Path | None = None) -> Tuple[str, bool]:
    """Trả về (data_uri_đã_nén_nhẹ, is_file_image)."""
    logo_path = find_company_logo_path(project_root)
    if logo_path is not None:
        return _encode_logo_file_cached(str(logo_path), logo_path.stat().st_mtime_ns, 180), True
    return _fallback_logo_svg_data_uri(), False


def build_brand_card_html(logo_uri: str) -> str:
    """Sinh HTML khối Logo & thông tin đơn vị phát triển dạng ngang siêu gọn trên thanh Sidebar."""
    return (
        '<div class="nhapho-brand-card">'
        '<div class="nhapho-brand-top">'
        '<div class="nhapho-brand-logo-wrap">'
        f'<img class="nhapho-brand-logo" src="{logo_uri}" alt="Logo Nguyễn Gia"/>'
        "</div>"
        '<div class="nhapho-brand-meta">'
        f'<div class="nhapho-brand-company">{AUTHOR_COMPANY_LINE}</div>'
        f'<div class="nhapho-brand-author">{AUTHOR_NAME}</div>'
        f'<div class="nhapho-brand-phone">{AUTHOR_PHONE}</div>'
        "</div>"
        "</div>"
        f'<div class="nhapho-brand-free">{APP_FREE_NOTICE} • '
        f'<span class="nhapho-brand-ver">Phiên bản: {APP_VERSION}</span>'
        "</div>"
        "</div>"
    )


@lru_cache(maxsize=32)
def _build_theme_css_base(
    theme_key: str = DEFAULT_THEME_KEY,
    font_size: str = "15px",
    compact: bool = False,
    custom_accent: str | None = None,
    st_base_dark: bool = True,
) -> str:
    """
    Sinh chuỗi CSS tự chủ hoàn toàn cho cả 8 bảng màu (4 Tối + 4 Sáng),
    khóa nền/chữ đồng bộ cho Input, NumberInput, Selectbox, SegmentedControl và Alert.
    """
    t = dict(THEME_PRESETS.get(theme_key, THEME_PRESETS[DEFAULT_THEME_KEY]))
    if custom_accent and isinstance(custom_accent, str) and custom_accent.startswith("#") and len(custom_accent) in (4, 7):
        t["accent"] = custom_accent

    pad_top = "1.1rem" if compact else "2.0rem"
    pad_side = "1.4rem" if compact else "2.4rem"
    is_light = t.get("mode") == "light"
    surface_elev = t.get("surface_elev", t["surface_bg"])
    border_strong = t.get("border_strong", t["border"])
    role_color = "#dc2626" if is_light else "#f87171"
    alert_bg = t["surface_bg"] if is_light else t["surface_bg"]
    info_text = "#0369a1" if is_light else "#38bdf8"
    danger_bg = "#fef2f2" if is_light else "rgba(201,42,42,0.18)"
    danger_txt = "#991b1b" if is_light else "#fecaca"
    success_bg = "#f0fdf4" if is_light else "rgba(22,163,74,0.18)"
    success_txt = "#166534" if is_light else "#bbf7d0"
    warn_bg = "#fffbeb" if is_light else "rgba(217,119,6,0.18)"
    warn_txt = "#92400e" if is_light else "#fde68a"
    card_shadow = "0 1px 3px rgba(15,23,42,0.07),0 1px 2px rgba(15,23,42,0.04)" if is_light else "0 1px 4px rgba(0,0,0,0.28)"
    subtab_shadow = "0 1px 2px rgba(15,23,42,0.10)" if is_light else "0 1px 3px rgba(0,0,0,0.35)"
    input_border = border_strong if is_light else t["border"]
    link_color = t["accent"] if is_light else "#38bdf8"

    mode_overrides = (
        f":root{{"
        f"--primary-color:{t['accent']};--background-color:{t['app_bg']};"
        f"--secondary-background-color:{t['surface_bg']};--text-color:{t['text_main']};"
        f"--nhapho-bg:{t['app_bg']};--nhapho-sidebar:{t['sidebar_bg']};"
        f"--nhapho-surface:{t['surface_bg']};--nhapho-surface-elev:{surface_elev};"
        f"--nhapho-input:{t['input_bg']};--nhapho-text:{t['text_main']};"
        f"--nhapho-muted:{t['text_muted']};--nhapho-border:{t['border']};"
        f"--nhapho-border-strong:{border_strong};--nhapho-accent:{t['accent']};"
        f"--nhapho-accent-soft:{t['accent_soft']};--nhapho-card-shadow:{card_shadow};"
        f"--nhapho-info-text:{info_text};--nhapho-danger-bg:{danger_bg};--nhapho-danger-txt:{danger_txt};"
        f"--nhapho-success-bg:{success_bg};--nhapho-success-txt:{success_txt};"
        f"--nhapho-warn-bg:{warn_bg};--nhapho-warn-txt:{warn_txt};"
        f"}}"
        f"[data-testid='stAppViewContainer']{{color-scheme:{'light' if is_light else 'dark'};}}"
        # 1. TẦNG 4 — Nhãn ô nhập gọn (muted) vs Con số / dữ liệu nhập sắc nét (tabular-nums)
        f"[data-testid='stWidgetLabel'],[data-testid='stWidgetLabel'] label,[data-testid='stWidgetLabel'] p{{"
        f"color:{t['text_muted']} !important;font-size:0.82rem !important;font-weight:600 !important;"
        f"letter-spacing:0.008em;line-height:1.3 !important;}}"
        f"[data-testid='stTextInputRootElement'],[data-testid='stTextInputRootElement']>div,"
        f"[data-testid='stNumberInputContainer'],[data-testid='stNumberInputContainer']>div,"
        f"[data-testid='stTextInput'] [data-baseweb='input'],[data-testid='stTextInput'] [data-baseweb='base-input'],"
        f"[data-testid='stNumberInput'] [data-baseweb='input'],[data-testid='stNumberInput'] [data-baseweb='base-input'],"
        f"[data-testid='stTextArea'] [data-baseweb='textarea'],[data-testid='stTextArea'] [data-baseweb='base-input'],"
        f"[data-testid='stSelectbox'] [data-baseweb='select']>div,"
        f"[data-testid='stSelectbox'] [data-baseweb='select']>div>div,"
        f"[data-testid='stMultiSelect'] [data-baseweb='select']>div,"
        f"[data-testid='stMultiSelect'] [data-baseweb='select']>div>div,"
        f"[data-testid='stDateInput'] [data-baseweb='input']{{"
        f"background-color:{t['input_bg']} !important;color:{t['text_main']} !important;"
        f"border-color:{input_border} !important;}}"
        f"[data-testid='stTextInput'] [data-baseweb='input']:focus-within,"
        f"[data-testid='stNumberInput'] [data-baseweb='input']:focus-within,"
        f"[data-testid='stTextArea'] [data-baseweb='textarea']:focus-within,"
        f"[data-testid='stSelectbox'] [data-baseweb='select']>div:focus-within{{"
        f"border-color:{t['accent']} !important;box-shadow:0 0 0 1px {t['accent']} !important;}}"
        f"[data-testid='stTextInput'] input,[data-testid='stNumberInput'] input,"
        f"[data-testid='stTextArea'] textarea,[data-testid='stSelectbox'] input,"
        f"[data-testid='stMultiSelect'] input,[data-testid='stDateInput'] input{{"
        f"background-color:{t['input_bg']} !important;color:{t['text_main']} !important;"
        f"-webkit-text-fill-color:{t['text_main']} !important;caret-color:{t['text_main']} !important;"
        f"font-weight:600 !important;}}"
        f"[data-testid='stNumberInput'] input{{"
        f"font-variant-numeric:tabular-nums !important;font-weight:700 !important;font-size:0.94rem !important;}}"
        f"[data-testid='stTextInput'] input::placeholder,[data-testid='stNumberInput'] input::placeholder,"
        f"[data-testid='stTextArea'] textarea::placeholder{{"
        f"color:{t['text_muted']} !important;-webkit-text-fill-color:{t['text_muted']} !important;opacity:0.75 !important;font-weight:400 !important;}}"
        f"[data-testid='stSelectbox'] [data-baseweb='select'] span,"
        f"[data-testid='stSelectbox'] [data-baseweb='select'] div,"
        f"[data-testid='stSelectbox'] [data-baseweb='select'] svg,"
        f"[data-testid='stMultiSelect'] [data-baseweb='select'] div,"
        f"[data-testid='stMultiSelect'] [data-baseweb='select'] svg{{"
        f"color:{t['text_main']} !important;fill:{t['text_main']} !important;}}"
        f"[data-testid='stMultiSelect'] span[data-baseweb='tag']{{"
        f"background-color:{t['accent']} !important;color:#ffffff !important;}}"
        f"[data-testid='stMultiSelect'] span[data-baseweb='tag'] span,"
        f"[data-testid='stMultiSelect'] span[data-baseweb='tag'] svg{{"
        f"color:#ffffff !important;fill:#ffffff !important;}}"
        f"button[data-testid='stNumberInputStepDown'],button[data-testid='stNumberInputStepUp']{{"
        f"background-color:{surface_elev} !important;color:{t['text_main']} !important;"
        f"border-color:{input_border} !important;}}"
        f"button[data-testid='stNumberInputStepDown'] svg,button[data-testid='stNumberInputStepUp'] svg{{"
        f"fill:{t['text_main']} !important;color:{t['text_main']} !important;}}"
        # Checkbox / Toggle / Radio text rõ nét trên cả Light & Dark
        f"[data-testid='stCheckbox'] label p,[data-testid='stCheckbox'] span,"
        f"[data-testid='stToggle'] label p,[data-testid='stRadio'] label p{{"
        f"color:{t['text_main']} !important;font-weight:500 !important;}}"
        # 2. Menu xổ xuống của Selectbox / Multiselect / Popover
        f"div[data-baseweb='popover'],div[data-baseweb='popover']>div,div[data-baseweb='menu'],"
        f"div[data-baseweb='popover'] ul,div[data-baseweb='popover'] li[role='option']{{"
        f"background-color:{t['surface_bg']} !important;color:{t['text_main']} !important;"
        f"border-color:{t['border']} !important;}}"
        f"div[data-baseweb='popover'] li[role='option']:hover,"
        f"div[data-baseweb='popover'] li[aria-selected='true']{{"
        f"background-color:{t['accent_soft']} !important;color:{t['text_main']} !important;font-weight:600 !important;}}"
        # 3. Nút phụ & Nút chính
        f"button[kind='secondary'],button[data-testid='stBaseButton-secondary'],"
        f"[data-testid='stDownloadButton'] button,[data-testid='stPopover'] button{{"
        f"background-color:{t['surface_bg']} !important;color:{t['text_main']} !important;"
        f"border:1px solid {input_border} !important;box-shadow:{card_shadow};}}"
        f"button[kind='secondary'] p,button[kind='secondary'] span,"
        f"button[data-testid='stBaseButton-secondary'] p,button[data-testid='stBaseButton-secondary'] span,"
        f"[data-testid='stDownloadButton'] button p,[data-testid='stPopover'] button p,"
        f"[data-testid='stPopover'] button svg{{"
        f"color:{t['text_main']} !important;fill:{t['text_main']} !important;}}"
        f"button[kind='secondary']:hover,button[data-testid='stBaseButton-secondary']:hover,"
        f"[data-testid='stDownloadButton'] button:hover,[data-testid='stPopover'] button:hover{{"
        f"background-color:{t['accent_soft']} !important;border-color:{t['accent']} !important;"
        f"color:{t['text_main']} !important;}}"
        f"button[kind='primary'],button[data-testid='stBaseButton-primary']{{"
        f"background-color:{t['accent']} !important;border-color:{t['accent']} !important;color:#ffffff !important;}}"
        f"button[kind='primary'] p,button[kind='primary'] span,"
        f"button[data-testid='stBaseButton-primary'] p,button[data-testid='stBaseButton-primary'] span{{"
        f"color:#ffffff !important;font-weight:700 !important;}}"
        # 4. TẦNG 2 — Tab con (st.segmented_control / stButtonGroup) dạng khay pill gọn, tách biệt Tab cha
        f"[data-testid='stButtonGroup'],[data-baseweb='button-group'],[data-testid='stSegmentedControl']{{"
        f"background-color:{surface_elev} !important;border:1px solid {t['border']} !important;"
        f"border-radius:10px !important;padding:3px !important;gap:3px !important;}}"
        f"[data-testid='stButtonGroup'] button,[data-baseweb='button-group'] button,"
        f"[data-testid='stSegmentedControl'] button,button[data-testid*='segmented_control']{{"
        f"background-color:transparent !important;color:{t['text_muted']} !important;"
        f"border:1px solid transparent !important;border-radius:7px !important;"
        f"font-size:0.84rem !important;font-weight:600 !important;padding:5px 11px !important;box-shadow:none !important;}}"
        f"[data-testid='stButtonGroup'] button p,[data-testid='stButtonGroup'] button span,"
        f"[data-baseweb='button-group'] button p,[data-baseweb='button-group'] button span,"
        f"[data-testid='stSegmentedControl'] button p,[data-testid='stSegmentedControl'] button span{{"
        f"color:inherit !important;font-weight:inherit !important;font-size:inherit !important;}}"
        f"[data-testid='stButtonGroup'] button:hover,[data-baseweb='button-group'] button:hover,"
        f"[data-testid='stSegmentedControl'] button:hover{{"
        f"background-color:{t['surface_bg']} !important;border-color:{t['border']} !important;"
        f"color:{t['text_main']} !important;}}"
        f"[data-testid='stButtonGroup'] button[aria-checked='true'],"
        f"[data-testid='stButtonGroup'] button[aria-pressed='true'],"
        f"[data-testid='stButtonGroup'] button[data-testid*='Active'],"
        f"[data-baseweb='button-group'] button[aria-checked='true'],"
        f"[data-baseweb='button-group'] button[aria-pressed='true'],"
        f"[data-baseweb='button-group'] button[data-testid*='Active'],"
        f"[data-testid='stSegmentedControl'] button[aria-checked='true'],"
        f"[data-testid='stSegmentedControl'] button[aria-pressed='true'],"
        f"button[data-testid*='segmented_controlActive']{{"
        f"background-color:{t['surface_bg']} !important;color:{t['accent']} !important;"
        f"border:1.5px solid {t['accent']} !important;font-weight:700 !important;box-shadow:{subtab_shadow} !important;}}"
        f"[data-testid='stButtonGroup'] button[aria-checked='true'] p,"
        f"[data-testid='stButtonGroup'] button[aria-pressed='true'] p,"
        f"[data-testid='stButtonGroup'] button[data-testid*='Active'] p,"
        f"[data-baseweb='button-group'] button[aria-checked='true'] p,"
        f"[data-baseweb='button-group'] button[aria-pressed='true'] p,"
        f"[data-baseweb='button-group'] button[data-testid*='Active'] p{{"
        f"color:{t['accent']} !important;font-weight:700 !important;}}"
        # 5. Hộp thông báo st.info / st.warning / st.success / st.error (nền & chữ luôn tương phản cao)
        f"div[data-testid='stAlert']>div,div[data-testid='stAlertContainer'],div[data-testid='stAlert'] [role='alert']{{"
        f"background-color:{alert_bg} !important;border:1px solid {t['border']} !important;"
        f"color:{t['text_main']} !important;box-shadow:{card_shadow};}}"
        f"div[data-testid='stAlert'] p,div[data-testid='stAlert'] span,div[data-testid='stAlert'] li,"
        f"div[data-testid='stAlert'] strong,div[data-testid='stAlert'] code{{"
        f"color:{t['text_main']} !important;}}"
        f"[data-testid='stAlertContentInfo']{{border-left:4px solid #2563eb !important;padding-left:10px !important;}}"
        f"[data-testid='stAlertContentWarning']{{border-left:4px solid #d97706 !important;padding-left:10px !important;}}"
        f"[data-testid='stAlertContentSuccess']{{border-left:4px solid #16a34a !important;padding-left:10px !important;}}"
        f"[data-testid='stAlertContentError']{{border-left:4px solid #dc2626 !important;padding-left:10px !important;}}"
        # 6. TẦNG 3 — Độ sâu khối (Metric, Form, Expander, Tab cha, Markdown Table, Link)
        f"div[data-testid='stMetric']{{background:{t['surface_bg']};border:1px solid {t['border']};"
        f"border-radius:10px;padding:11px 14px;box-shadow:{card_shadow};}}"
        f"div[data-testid='stMetricLabel'] p{{font-size:0.79rem !important;font-weight:600 !important;"
        f"color:{t['text_muted']} !important;margin-bottom:2px !important;}}"
        f"div[data-testid='stMetricValue'],div[data-testid='stMetricValue']>div{{"
        f"font-size:1.38rem !important;font-weight:800 !important;font-variant-numeric:tabular-nums !important;"
        f"letter-spacing:-0.015em;color:{t['text_main']} !important;}}"
        f"div[data-testid='stMetricDelta']{{background-color:{t['accent_soft']} !important;"
        f"color:{t['text_main']} !important;border:1px solid {t['border']} !important;"
        f"border-radius:6px;padding:2px 7px;font-variant-numeric:tabular-nums !important;}}"
        f"div[data-testid='stMetricDelta'] div,div[data-testid='stMetricDelta'] span,"
        f"div[data-testid='stMetricDelta'] p{{background-color:transparent !important;"
        f"color:{t['text_main']} !important;font-weight:600 !important;}}"
        f"div[data-testid='stMetricDelta'] svg{{color:{t['text_main']} !important;fill:{t['text_main']} !important;}}"
        f"div[data-testid='stForm']{{background-color:{t['surface_bg']} !important;"
        f"border:1px solid {t['border']} !important;border-radius:10px !important;box-shadow:{card_shadow};}}"
        f"div[data-testid='stMarkdownContainer'] a{{color:{link_color} !important;text-decoration:underline;}}"
        f"div[data-testid='stMarkdownContainer'] table{{width:100%;border-collapse:collapse;margin:8px 0;"
        f"background:{t['surface_bg']};border:1px solid {t['border']};border-radius:8px;overflow:hidden;}}"
        f"div[data-testid='stMarkdownContainer'] th{{background:{surface_elev} !important;color:{t['text_main']} !important;"
        f"font-weight:700 !important;border:1px solid {t['border']} !important;padding:6px 10px !important;text-align:left;}}"
        f"div[data-testid='stMarkdownContainer'] td{{color:{t['text_main']} !important;"
        f"border:1px solid {t['border']} !important;padding:6px 10px !important;}}"
        f"code{{background-color:{t['accent_soft']} !important;color:{t['text_main']} !important;"
        f"border:1px solid {t['border']} !important;border-radius:4px;padding:1px 5px;}}"
        f"pre,pre code{{background-color:{t['surface_bg']} !important;color:{t['text_main']} !important;"
        f"border:none !important;}}"
        f"[data-testid='stSliderThumbValue'],[data-testid='stSliderTickBarMin'],"
        f"[data-testid='stSliderTickBarMax']{{color:{t['text_main']} !important;font-variant-numeric:tabular-nums;}}"
        f"[data-testid='stTooltipContent'],div[data-baseweb='tooltip']>div{{"
        f"background-color:{t['surface_bg']} !important;color:{t['text_main']} !important;"
        f"border:1px solid {t['border']} !important;}}"
        # Tab cha (st.tabs): lớn hơn, gạch chân đậm, nền tint khi active
        f"div[data-baseweb='tab-list']{{gap:4px !important;border-bottom:2px solid {t['border']} !important;"
        f"margin-bottom:0.75rem !important;}}"
        f"button[data-baseweb='tab']{{color:{t['text_muted']} !important;font-size:0.94rem !important;"
        f"font-weight:600 !important;padding:8px 14px !important;border-radius:8px 8px 0 0 !important;"
        f"background-color:transparent !important;}}"
        f"button[data-baseweb='tab'] p{{color:inherit !important;font-weight:inherit !important;font-size:inherit !important;}}"
        f"button[data-baseweb='tab']:hover{{background-color:{surface_elev} !important;color:{t['text_main']} !important;}}"
        f"button[data-baseweb='tab'][aria-selected='true']{{"
        f"background-color:{t['accent_soft']} !important;color:{t['accent']} !important;"
        f"border-bottom:3px solid {t['accent']} !important;font-weight:700 !important;}}"
        # Expander: header nền surface_elev tách bạch phần thân surface_bg
        f"div[data-testid='stExpander']{{background:{t['surface_bg']} !important;"
        f"border:1px solid {t['border']} !important;border-radius:10px !important;box-shadow:{card_shadow};overflow:hidden;}}"
        f"div[data-testid='stExpander'] summary{{background-color:{surface_elev} !important;"
        f"color:{t['text_main']} !important;font-weight:650 !important;}}"
        f"div[data-testid='stExpander'] summary p,div[data-testid='stExpander'] summary span,"
        f"div[data-testid='stExpander'] summary svg{{color:{t['text_main']} !important;fill:{t['text_main']} !important;}}"
        f"div[data-testid='stExpanderDetails']{{background-color:{t['surface_bg']} !important;"
        f"border-top:1px solid {t['border']} !important;}}"
        f"[data-testid='stFileUploaderDropzone']{{background-color:{t['input_bg']} !important;"
        f"color:{t['text_main']} !important;border:1.5px dashed {input_border} !important;}}"
        f"[data-testid='stFileUploaderDropzone'] small,[data-testid='stFileUploaderDropzone'] span{{"
        f"color:{t['text_muted']} !important;}}"
        f"[data-testid='stHeader'] button,[data-testid='stHeader'] svg{{"
        f"color:{t['text_main']} !important;fill:{t['text_main']} !important;}}"
        # 7. Đồng bộ Bảng tính & Bảng thông số (st.table, st.dataframe, st.data_editor, #portal, toolbar)
        f"[data-testid='stTable'] table{{width:100%;border-collapse:collapse;background:{t['surface_bg']} !important;"
        f"border:1px solid {t['border']} !important;border-radius:8px;overflow:hidden;box-shadow:{card_shadow};}}"
        f"[data-testid='stTable'] th{{background:{surface_elev} !important;color:{t['text_main']} !important;"
        f"font-weight:700 !important;border-color:{t['border']} !important;}}"
        f"[data-testid='stTable'] td{{background:{t['surface_bg']} !important;color:{t['text_main']} !important;"
        f"border-color:{t['border']} !important;font-variant-numeric:tabular-nums;}}"
        f"[data-testid='stDataFrame'],[data-testid='stDataEditor']{{"
        f"border:1px solid {t['border']} !important;border-radius:9px !important;box-shadow:{card_shadow};}}"
        f"[data-testid='stDataFrame'] .dvn-scroller,[data-testid='stDataEditor'] .dvn-scroller,"
        f"[data-testid='stDataFrame'] .dvn-scroll-inner,[data-testid='stDataEditor'] .dvn-scroll-inner{{"
        f"background:transparent !important;}}"
        f"[data-testid='stElementToolbar']{{background-color:{t['surface_bg']} !important;"
        f"border:1px solid {t['border']} !important;box-shadow:{card_shadow};}}"
        f"[data-testid='stElementToolbar'] button,[data-testid='stElementToolbar'] svg{{"
        f"color:{t['text_main']} !important;fill:{t['text_main']} !important;}}"
        f"[data-testid='stPlotlyChart']{{border-radius:9px;overflow:hidden;}}"
        + (
            # Khi config.toml base='dark' nhưng người dùng chọn Light Mode:
            # Đảo riêng <canvas> Glide Data Grid kèm hue-rotate(180deg) để nền trắng, chữ đậm, giữ nguyên màu xanh/đỏ/vàng
            f"[data-testid='stDataFrame'] canvas,[data-testid='stDataEditor'] canvas{{"
            f"filter:invert(1) hue-rotate(180deg) brightness(1.05) contrast(0.98) !important;}}"
            f"#portal .gdg-overlay,#portal .gdg-input,#portal textarea,#portal input,.gdg-portal .gdg-overlay,"
            f".gdg-search-bar,.gdg-search-bar input{{"
            f"background-color:{t['input_bg']} !important;color:{t['text_main']} !important;"
            f"-webkit-text-fill-color:{t['text_main']} !important;border-color:{t['accent']} !important;}}"
            f".gdg-search-bar svg{{fill:{t['text_main']} !important;color:{t['text_main']} !important;}}"
            f"[data-testid='stJson'],[data-testid='stCode'],[data-testid='stCode'] pre{{"
            f"background-color:{t['surface_bg']} !important;color:{t['text_main']} !important;"
            f"border:1px solid {t['border']} !important;border-radius:8px;}}"
            if (is_light and st_base_dark)
            else ""
        )
    )

    anti_flicker_css = (
        "[data-stale='true']{opacity:1 !important;transition:none !important;}"
        ".nhapho-tabbar-marker,.nhapho-apply-marker-pending,.nhapho-apply-marker-synced{display:none !important;}"
    )

    return (
        "<style>"
        f"{anti_flicker_css}"
        f"html,body,[data-testid='stAppViewContainer']{{font-size:{font_size};}}"
        f"[data-testid='stAppViewContainer']{{background-color:{t['app_bg']} !important;color:{t['text_main']} !important;}}"
        f"[data-testid='stHeader']{{background-color:{t['app_bg']} !important;border-bottom:1px solid {t['border']};}}"
        f"[data-testid='stSidebar']{{background-color:{t['sidebar_bg']} !important;border-right:1px solid {t['border']};}}"
        f"[data-testid='stSidebar'] h1,[data-testid='stSidebar'] h2,[data-testid='stSidebar'] h3,"
        f"[data-testid='stSidebar'] p,[data-testid='stSidebar'] label{{color:{t['text_main']};}}"
        f".block-container{{padding-top:{pad_top} !important;padding-left:{pad_side} !important;padding-right:{pad_side} !important;}}"
        # TẦNG 1 — Phân cấp tiêu đề trang (h1) vs tiêu đề khu vực (h2, h3, h4)
        f"h1,h2,h3,h4,p,label{{color:{t['text_main']};}}"
        f".block-container h1{{font-size:1.56rem !important;font-weight:800 !important;letter-spacing:-0.015em;"
        f"line-height:1.25 !important;padding-bottom:0.35rem;margin-bottom:0.65rem !important;border-bottom:2px solid {t['border']};}}"
        f".block-container h2{{font-size:1.24rem !important;font-weight:750 !important;letter-spacing:-0.01em;"
        f"line-height:1.30 !important;margin-top:0.85rem !important;margin-bottom:0.45rem !important;}}"
        f".block-container h3{{font-size:1.05rem !important;font-weight:700 !important;line-height:1.32 !important;"
        f"margin-top:0.65rem !important;margin-bottom:0.35rem !important;}}"
        f"[data-testid='stMetricLabel'],.stCaption,small{{color:{t['text_muted']} !important;}}"
        f"[data-testid='stMetricValue']{{color:{t['text_main']} !important;}}"
        f"{mode_overrides}"
        ".nhapho-swatch-bar{display:flex;align-items:center;justify-content:space-between;"
        f"padding:6px 10px;border-radius:8px;background:{t['surface_bg']};color:{t['text_main']};"
        f"border:1px solid {t['border']};margin:6px 0 8px 0;font-size:0.78rem;}}"
        ".nhapho-swatches{display:inline-flex;align-items:center;gap:5px;}"
        ".nhapho-dot{width:14px;height:14px;border-radius:50%;display:inline-block;border:1px solid #94a3b8;}"
        "section[data-testid='stSidebar'] [data-testid='stSidebarUserContent']{padding-top:0.65rem !important;padding-bottom:0.85rem !important;}"
        "section[data-testid='stSidebar'] [data-testid='stVerticalBlock']{gap:0.55rem !important;}"
        "section[data-testid='stSidebar'] [data-testid='stMarkdown'],"
        "section[data-testid='stSidebar'] [data-testid='stMarkdownContainer']{margin-bottom:0 !important;}"
        "section[data-testid='stSidebar'] [data-testid='stMarkdownContainer'] p{margin-bottom:0.15rem !important;}"
        "section[data-testid='stSidebar'] [data-testid='stExpander'] summary{padding-top:0.35rem !important;padding-bottom:0.35rem !important;font-size:0.83rem !important;}"
        "section[data-testid='stSidebar'] [data-testid='stTextInput'] label{min-height:auto !important;margin-bottom:2px !important;}"
        "section[data-testid='stSidebar'] [data-testid='stTextInput'] label p{font-size:0.75rem !important;line-height:1.25 !important;}"
        "section[data-testid='stSidebar'] [data-testid='stTextInput'] input{padding:0.26rem 0.50rem !important;font-size:0.80rem !important;min-height:1.95rem !important;}"
        "section[data-testid='stSidebar'] [data-testid='stRadio'] > div{gap:0.22rem !important;}"
        "section[data-testid='stSidebar'] [data-testid='stRadio'] label{padding:2px 0 !important;align-items:center !important;}"
        "section[data-testid='stSidebar'] [data-testid='stRadio'] p{font-size:0.84rem !important;line-height:1.35 !important;}"
        "section[data-testid='stSidebar'] hr{margin:0.55rem 0 !important;}"
        f".nhapho-sb-sec{{font-size:0.86rem;font-weight:700;color:{t['text_main']} !important;"
        f"border-left:3px solid {t['accent']};padding:2px 0 2px 8px;margin:4px 0 2px 0;line-height:1.3;display:block;}}"
        f".nhapho-sb-sep{{height:1px;background:{t['border']};margin:6px 0 2px 0;opacity:0.75;}}"
        f".nhapho-sb-sep-lg{{height:1px;background:{t['border']};margin:16px 0 6px 0;opacity:0.85;}}"
        ".nhapho-brand-card{display:flex;flex-direction:column;gap:5px;"
        f"padding:8px 9px;border-radius:8px;background:{t['surface_bg']};"
        f"border:1px solid {t['border']};border-top:3px solid {t['accent']};margin-bottom:2px;}}"
        ".nhapho-brand-top{display:flex;align-items:center;gap:8px;text-align:left;}"
        ".nhapho-brand-logo-wrap{background:#ffffff;border-radius:6px;padding:3px 5px;"
        "border:1px solid #e2e8f0;flex-shrink:0;display:inline-flex;align-items:center;justify-content:center;}"
        ".nhapho-brand-logo{max-height:46px;max-width:52px;width:auto;object-fit:contain;display:block;}"
        ".nhapho-brand-meta{min-width:0;flex:1;}"
        f".nhapho-brand-company{{font-size:0.74rem;font-weight:700;color:{t['text_main']} !important;line-height:1.25;}}"
        f".nhapho-brand-author{{font-size:0.72rem;font-weight:700;color:{role_color} !important;line-height:1.25;margin-top:2px;}}"
        f".nhapho-brand-phone{{font-size:0.71rem;font-weight:700;color:{t['text_main']} !important;line-height:1.22;margin-top:2px;}}"
        ".nhapho-brand-free{font-size:0.67rem;font-weight:700;color:#14532d !important;text-align:center;"
        "background:#dcfce7 !important;border:1px solid #86efac !important;"
        "border-radius:5px;padding:3px 6px;line-height:1.3;}"
        f".nhapho-brand-ver{{font-size:0.70rem;font-weight:700;color:{t['text_muted']} !important;}}"
        ".nhapho-brand-free .nhapho-brand-ver{color:#14532d !important;font-weight:800 !important;}"
        ".nhapho-step-pill{text-align:center;font-size:0.84rem;font-weight:700;"
        f"padding:6px 10px;border-radius:8px;background:{t['surface_bg']};color:{t['text_main']} !important;"
        f"border:1px solid {t['border']};}}"
        ".nhapho-footer{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;"
        f"margin-top:24px;padding:12px 16px;border-radius:10px;background:{t['surface_bg']};"
        f"border:1px solid {t['border']};border-left:5px solid {t['accent']};}}"
        ".nhapho-footer-left{display:flex;align-items:center;gap:12px;}"
        ".nhapho-footer-logo-wrap{background:#ffffff;border-radius:6px;padding:4px 6px;border:1px solid #e2e8f0;}"
        ".nhapho-footer-logo{height:44px;width:auto;object-fit:contain;display:block;}"
        f".nhapho-footer-name{{font-weight:700;font-size:0.90rem;color:{t['text_main']} !important;}}"
        f".nhapho-footer-co{{font-size:0.81rem;color:{t['text_muted']} !important;margin-top:2px;}}"
        ".nhapho-footer-tag{font-size:0.78rem;font-weight:700;color:#0d5c2f !important;"
        "background:#e6f4ec !important;padding:4px 10px;border-radius:999px;border:1px solid #86efac !important;}"
        ".nhapho-legend{display:flex;flex-wrap:wrap;row-gap:5px;column-gap:12px;align-items:center;"
        f"padding:5px 10px;border-radius:7px;background:{t['legend_bg']};border:1px solid {t['border']};"
        "margin-bottom:8px;font-size:0.75rem;line-height:1.35;}"
        ".nhapho-legend-item{display:inline-flex;align-items:center;gap:5px;line-height:1.35;}"
        ".nhapho-legend span.nhapho-pill{padding:1px 7px !important;font-size:0.70rem !important;line-height:1.35 !important;gap:4px !important;}"
        ".nhapho-zone-hdr{display:flex;align-items:center;justify-content:space-between;"
        f"flex-wrap:wrap;gap:6px;padding:8px 13px;border-radius:8px;margin:10px 0 10px 0;"
        f"border:1px solid {t['border']};box-shadow:{card_shadow};font-weight:600;font-size:0.95rem;}}"
        ".nhapho-zone-hdr span.nhapho-pill{padding:2px 8px !important;font-size:0.70rem !important;line-height:1.3 !important;gap:4px !important;}"
        ".nhapho-zone-title{display:block;font-weight:750;font-size:0.96rem;letter-spacing:-0.005em;}"
        ".nhapho-zone-sub{display:block;font-weight:400;font-size:0.80rem;opacity:0.88;margin-top:2px;}"
        f".nhapho-card{{background:{t['surface_bg']};border:1px solid {t['border']};border-radius:10px;"
        f"padding:14px 16px;box-shadow:{card_shadow};margin-bottom:10px;}}"
        f".nhapho-ctx-bar{{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;"
        f"padding:7px 12px;border-radius:9px;background:{t['surface_bg']};border:1px solid {t['border']};"
        f"border-left:4px solid {t['accent']};box-shadow:{card_shadow};margin-bottom:10px;font-size:0.84rem;color:{t['text_main']};}}"
        f".nhapho-zone-input{{background:{t['zone_in_bg']};border-left:4px solid #2563eb;color:{t['zone_in_txt']} !important;}}"
        f".nhapho-zone-input .nhapho-zone-title,.nhapho-zone-input .nhapho-zone-sub{{color:{t['zone_in_txt']} !important;}}"
        f".nhapho-zone-auto{{background:{t['zone_auto_bg']};border-left:4px solid #64748b;color:{t['zone_auto_txt']} !important;}}"
        f".nhapho-zone-auto .nhapho-zone-title,.nhapho-zone-auto .nhapho-zone-sub{{color:{t['zone_auto_txt']} !important;}}"
        f".nhapho-zone-mixed{{background:{t['zone_mix_bg']};border-left:4px solid #16a34a;color:{t['zone_mix_txt']} !important;}}"
        f".nhapho-zone-mixed .nhapho-zone-title,.nhapho-zone-mixed .nhapho-zone-sub{{color:{t['zone_mix_txt']} !important;}}"
        "span.nhapho-pill{display:inline-flex;align-items:center;gap:6px;padding:4px 10px;"
        "border-radius:999px;font-weight:700;font-size:0.82rem;white-space:nowrap;}"
        ".nhapho-legend span.nhapho-pill.nhapho-pill-input,.nhapho-zone-hdr span.nhapho-pill.nhapho-pill-input,"
        "span.nhapho-pill.nhapho-pill-input{background:#dbeafe !important;color:#1e40af !important;border:1px solid #93c5fd !important;}"
        ".nhapho-legend span.nhapho-pill.nhapho-pill-auto,.nhapho-zone-hdr span.nhapho-pill.nhapho-pill-auto,"
        "span.nhapho-pill.nhapho-pill-auto{background:#e2e8f0 !important;color:#1e293b !important;border:1px solid #94a3b8 !important;}"
        ".nhapho-legend span.nhapho-pill.nhapho-pill-check,.nhapho-zone-hdr span.nhapho-pill.nhapho-pill-check,"
        "span.nhapho-pill.nhapho-pill-check{background:#dcfce7 !important;color:#14532d !important;border:1px solid #4ade80 !important;}"
        ".nhapho-sync-banner{display:flex;align-items:center;justify-content:space-between;"
        "flex-wrap:wrap;gap:8px;padding:10px 14px;border-radius:8px;margin:10px 0 8px 0;"
        "font-size:0.9rem;font-weight:600;}"
        ".nhapho-sync-pending{background:#fef2f2 !important;border:1px solid #fca5a5 !important;"
        "border-left:5px solid #dc2626 !important;color:#991b1b !important;}"
        ".nhapho-sync-pending span{color:#991b1b !important;}"
        ".nhapho-sync-ok{background:#f0fdf4 !important;border:1px solid #86efac !important;"
        "border-left:5px solid #16a34a !important;color:#166534 !important;}"
        ".nhapho-sync-ok span{color:#166534 !important;}"
        ".st-key-nhapho_prelim_apply_pending button{"
        "background-color:#dc2626 !important;border:1px solid #b91c1c !important;"
        "color:#ffffff !important;font-weight:700 !important;}"
        ".st-key-nhapho_prelim_apply_pending button p{"
        "color:#ffffff !important;font-weight:700 !important;}"
        ".st-key-nhapho_prelim_apply_pending button:hover{"
        "background-color:#b91c1c !important;border-color:#991b1b !important;color:#ffffff !important;}"
        ".st-key-nhapho_prelim_apply_synced button{"
        "background-color:#16a34a !important;border:1px solid #15803d !important;"
        "color:#ffffff !important;font-weight:700 !important;}"
        ".st-key-nhapho_prelim_apply_synced button p{"
        "color:#ffffff !important;font-weight:700 !important;}"
        ".st-key-nhapho_prelim_apply_synced button:hover{"
        "background-color:#15803d !important;border-color:#166534 !important;color:#ffffff !important;}"
        ".js-plotly-plot{border-radius:8px;transition:box-shadow 0.15s ease,outline 0.15s ease;cursor:grab;}"
        ".js-plotly-plot:active{cursor:grabbing;}"
        f".js-plotly-plot.nhapho-plot-active{{outline:2px solid {t['accent']} !important;"
        "box-shadow:0 0 0 3px rgba(34,197,94,0.25) !important;position:relative;}"
        ".js-plotly-plot.nhapho-plot-active::after{"
        "content:'🔍 Đang chọn khung • Lăn chuột: Phóng to/Thu nhỏ | Kéo: Di chuyển | Nhấp đúp: Đặt lại | Click ngoài: Cuộn trang';"
        "position:absolute;left:10px;bottom:6px;z-index:20;pointer-events:none;font-size:11px;font-weight:700;"
        "padding:2px 8px;border-radius:5px;background:rgba(15,23,42,0.88);color:#f8fafc;"
        f"border:1px solid {t['accent']};}}"
        "iframe[height='0']{height:0 !important;min-height:0 !important;border:0 !important;"
        "margin:0 !important;padding:0 !important;display:block !important;overflow:hidden !important;}"
        "</style>"
    )


def build_responsive_css() -> str:
    """CSS tự động thích ứng theo kích thước màn hình (Laptop >1024px / Tablet <=1024px / Điện thoại <=768px) — không dùng :has()."""
    return (
        "/* === NHAPHO RESPONSIVE AUTO-ADAPTIVE LAYOUT === */"
        # --- TABLET & MAN HINH VUA (<= 1024px) ---
        "@media (max-width: 1024px){"
        '.block-container,[data-testid="stMainBlockContainer"]{padding-left:1rem !important;padding-right:1rem !important;}'
        '.st-key-nhapho_topnav div[data-testid="stHorizontalBlock"]'
        "{display:grid !important;grid-template-columns:repeat(3,minmax(0,1fr)) !important;gap:6px !important;}"
        '.st-key-nhapho_topnav div[data-testid="stHorizontalBlock"] > div'
        "{width:100% !important;min-width:0 !important;max-width:100% !important;flex:none !important;}"
        "}"
        # --- DIEN THOAI & MAN HINH HEP (<= 768px) ---
        "@media (max-width: 768px){"
        'html,body,[data-testid="stAppViewContainer"],section.stMain,.main{overflow-x:hidden !important;max-width:100vw !important;}'
        '.block-container,[data-testid="stMainBlockContainer"]{'
        "padding-top:2.6rem !important;padding-left:0.65rem !important;padding-right:0.65rem !important;"
        "padding-bottom:2rem !important;max-width:100% !important;}"
        'section[data-testid="stSidebar"]{max-width:86vw !important;}'
        "h1{font-size:1.30rem !important;line-height:1.28 !important;}"
        "h2{font-size:1.12rem !important;line-height:1.30 !important;}"
        "h3{font-size:1.00rem !important;line-height:1.32 !important;}"
        ".nhapho-zone-hdr{flex-direction:column !important;align-items:flex-start !important;gap:6px !important;padding:8px 10px !important;}"
        ".nhapho-zone-title{font-size:0.90rem !important;}"
        ".nhapho-zone-sub{font-size:0.76rem !important;}"
        ".nhapho-legend{row-gap:4px !important;column-gap:8px !important;font-size:0.72rem !important;padding:6px 8px !important;}"
        ".nhapho-sync-banner{flex-direction:column !important;align-items:flex-start !important;gap:6px !important;font-size:0.78rem !important;}"
        ".nhapho-footer{flex-direction:column !important;align-items:flex-start !important;gap:8px !important;padding:10px !important;}"
        ".nhapho-footer-logo{height:34px !important;}"
        # Mac dinh cac khoi da cot xep doc full-width de khong bi bop hep
        'div[data-testid="stHorizontalBlock"]{flex-direction:column !important;gap:0.55rem !important;}'
        'div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"],'
        'div[data-testid="stHorizontalBlock"] > div[data-testid="column"]'
        "{width:100% !important;min-width:100% !important;max-width:100% !important;flex:1 1 100% !important;}"
        # Giu 2 nut song song trong Sidebar (Luu du an / Tao moi)
        'section[data-testid="stSidebar"] div[data-testid="stHorizontalBlock"]'
        "{display:grid !important;grid-template-columns:repeat(2,minmax(0,1fr)) !important;gap:6px !important;}"
        'section[data-testid="stSidebar"] div[data-testid="stHorizontalBlock"] > div'
        "{width:100% !important;min-width:0 !important;max-width:100% !important;flex:none !important;}"
        # Thanh tien trinh 6 buoc tren cung: luoi 3x2 gon gang
        '.st-key-nhapho_topnav div[data-testid="stHorizontalBlock"]'
        "{display:grid !important;grid-template-columns:repeat(3,minmax(0,1fr)) !important;gap:5px !important;}"
        '.st-key-nhapho_topnav div[data-testid="stHorizontalBlock"] > div'
        "{width:100% !important;min-width:0 !important;max-width:100% !important;flex:none !important;}"
        '.st-key-nhapho_topnav div[data-testid="stHorizontalBlock"] button'
        "{padding:5px 4px !important;min-height:36px !important;}"
        '.st-key-nhapho_topnav div[data-testid="stHorizontalBlock"] button p'
        "{font-size:0.73rem !important;white-space:nowrap !important;overflow:hidden !important;text-overflow:ellipsis !important;}"
        # Thanh chuyen buoc cuoi trang: nhan buoc tren, 2 nut song song duoi
        '.st-key-nhapho_botnav div[data-testid="stHorizontalBlock"]'
        "{display:grid !important;grid-template-columns:repeat(2,minmax(0,1fr)) !important;gap:6px !important;}"
        '.st-key-nhapho_botnav div[data-testid="stHorizontalBlock"] > div'
        "{width:100% !important;min-width:0 !important;max-width:100% !important;flex:none !important;}"
        '.st-key-nhapho_botnav div[data-testid="stHorizontalBlock"] > div:nth-child(2)'
        "{grid-column:1 / -1 !important;order:-1 !important;}"
        # The KPI gon gang, de doc tren dien thoai
        '[data-testid="stMetric"]{padding:8px 10px !important;}'
        '[data-testid="stMetricLabel"] p{font-size:0.76rem !important;line-height:1.25 !important;}'
        '[data-testid="stMetricValue"]{font-size:1.10rem !important;line-height:1.25 !important;}'
        '[data-testid="stMetricDelta"]{font-size:0.74rem !important;}'
        # Day Tab Lazy: 1 hang vuot ngang muot
        '[data-testid="stButtonGroup"],[data-baseweb="button-group"]{'
        "display:flex !important;flex-wrap:nowrap !important;overflow-x:auto !important;"
        "-webkit-overflow-scrolling:touch !important;max-width:100% !important;gap:4px !important;padding-bottom:3px !important;}"
        '[data-testid="stButtonGroup"] button,[data-baseweb="button-group"] button{'
        "flex:0 0 auto !important;white-space:nowrap !important;font-size:0.78rem !important;"
        "padding:6px 10px !important;min-height:36px !important;}"
        '[data-testid="stRadio"] > div[role="radiogroup"]{'
        "flex-wrap:nowrap !important;overflow-x:auto !important;-webkit-overflow-scrolling:touch !important;max-width:100% !important;}"
        # Chuan cam ung, chong tu phong to iOS Safari & cuon muot qua bieu do/bang
        'input[type="text"],input[type="number"],textarea,[data-baseweb="select"] input{font-size:16px !important;}'
        ".stButton > button,.stDownloadButton > button{min-height:40px !important;}"
        ".js-plotly-plot,.js-plotly-plot .plot-container,.js-plotly-plot .svg-container{max-width:100% !important;}"
        ".js-plotly-plot .nsewdrag,.js-plotly-plot .draglayer{touch-action:pan-y !important;}"
        '[data-testid="stDataFrame"],[data-testid="stDataEditor"]{max-width:100% !important;overflow-x:auto !important;}'
        "}"
        # --- DIEN THOAI MAN HINH NHO (<= 420px) ---
        "@media (max-width: 420px){"
        '.st-key-nhapho_topnav div[data-testid="stHorizontalBlock"] button p{font-size:0.68rem !important;}'
        "}"
    )


@_nhapho_wraps(_build_theme_css_base)
def build_theme_css(*args, **kwargs) -> str:
    css = _build_theme_css_base(*args, **kwargs)
    if "</style>" in css:
        head, tail = css.rsplit("</style>", 1)
        return head + build_responsive_css() + "</style>" + tail
    return css + "<style>" + build_responsive_css() + "</style>"


def inject_ux_styles() -> None:
    """Nạp CSS toàn ứng dụng theo giao diện người dùng đang chọn (mặc định Nguyễn Gia Dark)."""
    theme_key = st.session_state.get("ui_theme_mode", DEFAULT_THEME_KEY)
    sync_drawing_bg_with_theme(theme_key)
    font_lbl = st.session_state.get("ui_font_scale", "Tiêu chuẩn (15px)")
    compact = bool(st.session_state.get("ui_compact_mode", False))
    use_custom_accent = bool(st.session_state.get("ui_use_custom_accent", False))
    custom_accent = st.session_state.get("ui_custom_accent_color") if use_custom_accent else None
    font_size = FONT_SCALE_PRESETS.get(font_lbl, "15px")
    try:
        st_base_dark = str(st.get_option("theme.base") or "dark").strip().lower() != "light"
    except Exception:
        st_base_dark = True
    st.markdown(
        build_theme_css(
            theme_key=theme_key,
            font_size=font_size,
            compact=compact,
            custom_accent=custom_accent,
            st_base_dark=st_base_dark,
        ),
        unsafe_allow_html=True,
    )


def render_brand_and_theme_sidebar() -> None:
    """
    Hiển thị trên thanh Sidebar:
    1. Logo Công ty Nguyễn Gia (đã nén nhẹ ~6KB) & Thông tin đơn vị, liên hệ, bản quyền miễn phí, phiên bản V1.0.
    2. Bộ điều chỉnh giao diện gồm 8 bảng màu (mặc định Nguyễn Gia Dark), tùy chỉnh màu nhấn (Color Picker),
       cỡ chữ và chế độ thu gọn lề.
    """
    if "ui_theme_mode" not in st.session_state or st.session_state.ui_theme_mode not in THEME_PRESETS:
        st.session_state.ui_theme_mode = DEFAULT_THEME_KEY
    if "ui_font_scale" not in st.session_state:
        st.session_state.ui_font_scale = "Tiêu chuẩn (15px)"
    if "ui_compact_mode" not in st.session_state:
        st.session_state.ui_compact_mode = False
    if "ui_use_custom_accent" not in st.session_state:
        st.session_state.ui_use_custom_accent = False
    if "ui_custom_accent_color" not in st.session_state:
        st.session_state.ui_custom_accent_color = THEME_PRESETS[DEFAULT_THEME_KEY]["accent"]

    logo_uri, _ = get_logo_data_uri()

    with st.sidebar:
        st.markdown(build_brand_card_html(logo_uri), unsafe_allow_html=True)

        with st.expander("🎨 Điều chỉnh Giao diện (8 màu)", expanded=False):
            theme_keys = list(THEME_PRESETS.keys())
            cur_theme = st.session_state.ui_theme_mode
            chosen_theme = st.selectbox(
                "Chọn bảng màu đầy đủ (8 phương án)",
                theme_keys,
                index=theme_keys.index(cur_theme) if cur_theme in theme_keys else theme_keys.index(DEFAULT_THEME_KEY),
                format_func=lambda k: THEME_PRESETS[k]["label"],
                key="sel_ui_theme_full", help="Chọn 1 trong 8 chủ đề giao diện màu sáng/tối (mặc định Nguyễn Gia Dark) áp dụng toàn ứng dụng."
            )
            if chosen_theme != cur_theme:
                st.session_state.ui_theme_mode = chosen_theme
                sync_drawing_bg_with_theme(chosen_theme, force=True)
                st.rerun()

            st.session_state.ui_use_custom_accent = st.toggle(
                "Tự phối màu nhấn (Accent)",
                value=bool(st.session_state.ui_use_custom_accent),
                key="tgl_ui_custom_accent", help="Bật để tùy chỉnh màu nhấn (Accent) riêng cho nút bấm và thanh trạng thái."
            )
            active_preset = THEME_PRESETS[st.session_state.ui_theme_mode]
            if st.session_state.ui_use_custom_accent:
                st.session_state.ui_custom_accent_color = st.color_picker(
                    "Chọn màu nhấn chủ đạo",
                    value=st.session_state.ui_custom_accent_color,
                    key="cp_ui_accent",
                )
            display_accent = (
                st.session_state.ui_custom_accent_color
                if st.session_state.ui_use_custom_accent
                else active_preset["accent"]
            )

            swatch_html = (
                '<div class="nhapho-swatch-bar">'
                f"<span>Bảng màu: <b>{active_preset['mode'].upper()}</b></span>"
                '<span class="nhapho-swatches">'
                f'<span class="nhapho-dot" style="background:{active_preset["app_bg"]};" title="Màu nền"></span>'
                f'<span class="nhapho-dot" style="background:{active_preset["surface_bg"]};" title="Màu thẻ"></span>'
                f'<span class="nhapho-dot" style="background:{display_accent};" title="Màu nhấn"></span>'
                "</span>"
                "</div>"
            )
            st.markdown(swatch_html, unsafe_allow_html=True)

            font_keys = list(FONT_SCALE_PRESETS.keys())
            cur_font = st.session_state.ui_font_scale
            st.session_state.ui_font_scale = st.selectbox(
                "Cỡ chữ hiển thị",
                font_keys,
                index=font_keys.index(cur_font) if cur_font in font_keys else 1,
                key="sel_ui_font_scale", help="Điều chỉnh cỡ chữ giao diện cho phù hợp độ phân giải màn hình laptop hoặc màn hình lớn."
            )
            st.session_state.ui_compact_mode = st.toggle(
                "Thu gọn lề (tối ưu màn hình laptop)",
                value=bool(st.session_state.ui_compact_mode),
                key="tgl_ui_compact", help="Bật để thu gọn lề hai bên giúp mở rộng không gian hiển thị bảng số liệu và bản vẽ trên màn hình laptop."
            )

            if st.button("🔄 Khôi phục giao diện mặc định", width="stretch", key="btn_reset_ui_theme", help='Thực hiện thao tác: Khôi phục giao diện mặc định (kiểm tra lại thông số sau khi thay đổi).'):
                st.session_state.ui_theme_mode = DEFAULT_THEME_KEY
                st.session_state.ui_font_scale = "Tiêu chuẩn (15px)"
                st.session_state.ui_compact_mode = False
                st.session_state.ui_use_custom_accent = False
                st.session_state.ui_custom_accent_color = THEME_PRESETS[DEFAULT_THEME_KEY]["accent"]
                sync_drawing_bg_with_theme(DEFAULT_THEME_KEY, force=True)
                st.rerun()

    st.session_state["_brand_sidebar_active"] = True
    inject_ux_styles()
    inject_plot_click_zoom_script()
    st.markdown(_ACTION_BTN_STATUS_CSS, unsafe_allow_html=True)


def render_author_footer() -> None:
    """Hiển thị chân trang thương hiệu kèm Logo (đã nén nhẹ), liên hệ & phiên bản V1.0 ở cuối ứng dụng."""
    logo_uri, _ = get_logo_data_uri()
    html = (
        '<div class="nhapho-footer">'
        '<div class="nhapho-footer-left">'
        '<div class="nhapho-footer-logo-wrap">'
        f'<img class="nhapho-footer-logo" src="{logo_uri}" alt="Logo Nguyễn Gia"/>'
        "</div>"
        "<div>"
        f'<div class="nhapho-footer-name">{AUTHOR_COMPANY_LINE}</div>'
        f'<div class="nhapho-footer-co">{AUTHOR_NAME} • {AUTHOR_PHONE}</div>'
        f'<div class="nhapho-footer-co">{APP_FREE_NOTICE}</div>'
        "</div>"
        "</div>"
        f'<span class="nhapho-footer-tag">nhapho_struct_boq • {APP_VERSION}</span>'
        "</div>"
    )
    st.markdown(html, unsafe_allow_html=True)


def inject_plot_click_zoom_script() -> None:
    """
    Cài đặt bộ điều khiển Click-chọn-khung cho toàn bộ khung bản vẽ Plotly (chỉ nhúng 1 lần/phiên):
    - Chưa click chọn khung: chặn sự kiện lăn chuột đi vào Plotly để cuộn trang mượt mà.
    - Đã click chọn khung: mở khóa lăn chuột phóng to / thu nhỏ ngay tại vị trí con trỏ.
    """
    if st.session_state.get("_plot_zoom_js_injected", False):
        return
    try:
        st.iframe(
            """
            <script>
            (function() {
              try {
                try{var _fe=window.frameElement;if(_fe){_fe.style.height='0px';_fe.style.width='0px';_fe.style.border='0';var _bx=_fe.closest('[data-testid="stElementContainer"]')||_fe.parentElement;if(_bx){_bx.style.height='0px';_bx.style.minHeight='0px';_bx.style.margin='0';_bx.style.padding='0';_bx.style.overflow='hidden';}}}catch(_e){}
                const win = window.parent;
                const doc = win.document;
                if (!doc || win.__nhaphoPlotZoomInstalled) return;
                win.__nhaphoPlotZoomInstalled = true;

                let activePlot = null;

                function setFocus(plotEl) {
                  if (activePlot && activePlot !== plotEl) {
                    activePlot.classList.remove("nhapho-plot-active");
                  }
                  activePlot = plotEl || null;
                  if (activePlot) {
                    activePlot.classList.add("nhapho-plot-active");
                  }
                }

                doc.addEventListener("pointerdown", function(e) {
                  const plotEl = e.target && e.target.closest ? e.target.closest(".js-plotly-plot") : null;
                  if (plotEl) {
                    setFocus(plotEl);
                  } else if (activePlot) {
                    setFocus(null);
                  }
                }, true);

                doc.addEventListener("keydown", function(e) {
                  if (e.key === "Escape" && activePlot) {
                    setFocus(null);
                  }
                }, true);

                doc.addEventListener("wheel", function(e) {
                  const plotEl = e.target && e.target.closest ? e.target.closest(".js-plotly-plot") : null;
                  if (!plotEl) return;
                  if (activePlot && !doc.contains(activePlot)) {
                    activePlot = null;
                  }
                  if (plotEl !== activePlot) {
                    e.stopPropagation();
                  }
                }, { capture: true, passive: false });
              } catch (err) {
                /* Bỏ qua nếu môi trường không cho phép truy cập parent */
              }
            })();
            </script>
            """,
            height=1,
            width=1,
        )
        st.session_state["_plot_zoom_js_injected"] = True
    except Exception as exc:
        logger.debug("Không thể chèn script hỗ trợ zoom biểu đồ Plotly: %s", exc)
