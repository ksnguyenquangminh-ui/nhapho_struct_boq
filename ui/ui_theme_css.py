"""Facade quản lý giao diện, thương hiệu & CSS ứng dụng (đã tách gọn sang ui_theme_presets & ui_theme_styles)."""

from __future__ import annotations

import base64
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Tuple

import streamlit as st

from ui.ui_theme_presets import (  # noqa: F401
    APP_FREE_NOTICE,
    APP_VERSION,
    AUTHOR_COMPANY_LINE,
    AUTHOR_NAME,
    AUTHOR_PHONE,
    AUTHOR_SHORT_BRAND,
    DEFAULT_THEME_KEY,
    FONT_SCALE_PRESETS,
    THEME_PRESETS,
    _ACTION_BTN_STATUS_CSS,
    _DRAWING_BG_WIDGET_PREFIXES,
    get_active_theme_palette,
    is_light_theme,
    logger,
    sync_drawing_bg_with_theme,
)
from ui.ui_theme_styles import (  # noqa: F401
    _build_theme_css_base,
    build_responsive_css,
    build_theme_css,
)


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
