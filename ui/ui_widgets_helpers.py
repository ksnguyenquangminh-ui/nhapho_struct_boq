"""Các thành phần điều hướng tab lười, zoom đồ thị, banner đồng bộ & đánh giá kích thước TCVN."""

import base64
import logging
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Tuple
import streamlit as st
from functools import wraps as _nhapho_wraps

from ui.ui_theme_css import (
    logger,
    DEFAULT_THEME_KEY,
    THEME_PRESETS,
)

from ui.ui_theme_css import (
    inject_ux_styles,
)


def _normalize_tab_label_prefix(lbl: str) -> str:
    """Bỏ hậu tố số lượng dạng ' (12)' để giữ đúng tab đang mở khi số lượng cấu kiện thay đổi."""
    s = str(lbl or "").strip()
    if s.endswith(")") and "(" in s:
        head, tail = s.rsplit("(", 1)
        if tail[:-1].strip().isdigit():
            return head.strip()
    return s


def render_lazy_tab_bar(options: List[str], key: str, default_index: int = 0) -> str:
    """Thanh điều hướng Tab dạng Lazy dùng component gốc của Streamlit (nhanh, giữ đúng tab khi đổi số đếm (N))."""
    fallback = options[min(default_index, len(options) - 1)]
    last_key = f"_last_{key}"
    last_idx_key = f"_last_idx_{key}"

    def _resolve_saved(prev_val: object) -> str:
        if prev_val in options:
            return str(prev_val)
        if prev_val is not None:
            prev_pref = _normalize_tab_label_prefix(str(prev_val))
            for opt in options:
                if _normalize_tab_label_prefix(opt) == prev_pref:
                    return opt
        prev_idx = st.session_state.get(last_idx_key)
        if isinstance(prev_idx, int) and 0 <= prev_idx < len(options):
            return options[prev_idx]
        return fallback

    if last_key not in st.session_state:
        st.session_state[last_key] = fallback
    else:
        st.session_state[last_key] = _resolve_saved(st.session_state[last_key])

    if hasattr(st, "segmented_control"):
        if key not in st.session_state or st.session_state[key] not in options:
            st.session_state[key] = _resolve_saved(st.session_state.get(key, st.session_state[last_key]))
        val = st.segmented_control(
            label="Chọn mục",
            options=options,
            selection_mode="single",
            label_visibility="collapsed",
            key=key,
        )
        if val is None:
            return str(st.session_state[last_key])
        st.session_state[last_key] = str(val)
        st.session_state[last_idx_key] = options.index(str(val)) if str(val) in options else 0
        return str(val)

    if key in st.session_state and st.session_state[key] not in options:
        st.session_state[key] = _resolve_saved(st.session_state.get(key, st.session_state[last_key]))
    def_idx = options.index(st.session_state[last_key]) if st.session_state[last_key] in options else min(default_index, len(options) - 1)
    chosen = str(
        st.radio(
            label="Chọn mục",
            options=options,
            index=def_idx,
            horizontal=True,
            label_visibility="collapsed",
            key=key, help="Chuyển đổi nhanh giữa các tab con chức năng trong cùng trang làm việc."
        )
    )
    st.session_state[last_key] = chosen
    st.session_state[last_idx_key] = options.index(chosen) if chosen in options else 0
    return chosen




def render_input_auto_legend() -> None:
    """Hiển thị thanh chú giải siêu gọn (1 dòng, không chồng chữ khi xuống dòng) giúp nhận diện phần nhập liệu & tự tính."""
    if not st.session_state.get("_brand_sidebar_active", False):
        inject_ux_styles()
    theme_key = st.session_state.get("ui_theme_mode", DEFAULT_THEME_KEY)
    t = THEME_PRESETS.get(theme_key, THEME_PRESETS[DEFAULT_THEME_KEY])
    html = (
        '<div class="nhapho-legend">'
        f'<span style="font-weight:700;color:{t["legend_text"]};white-space:nowrap;">Quy ước:</span>'
        '<span class="nhapho-legend-item">'
        '<span class="nhapho-pill nhapho-pill-input">✍️ NGƯỜI DÙNG NHẬP / CHỌN</span>'
        f'<span style="color:{t["text_muted"]};">Ô mở chỉnh sửa</span>'
        "</span>"
        '<span class="nhapho-legend-item">'
        '<span class="nhapho-pill nhapho-pill-auto">🤖 HỆ THỐNG TỰ TÍNH</span>'
        f'<span style="color:{t["text_muted"]};">Chỉ đọc (tự tính theo TCVN)</span>'
        "</span>"
        '<span class="nhapho-legend-item">'
        '<span class="nhapho-pill nhapho-pill-check">📌 ĐỐI CHIẾU TCVN</span>'
        f'<span style="color:{t["text_muted"]};">Cảnh báo nếu &lt; đề xuất</span>'
        "</span>"
        "</div>"
    )
    st.markdown(html, unsafe_allow_html=True)


def render_zone_header(title: str, zone_type: str = "input", subtitle: str = "") -> None:
    """Vẽ thanh tiêu đề vùng phân tách rõ Người dùng nhập / Hệ thống tự tính / Hỗn hợp."""
    cfg = {
        "input": ("nhapho-zone-input", "nhapho-pill-input", "✍️ NGƯỜI DÙNG NHẬP"),
        "auto": ("nhapho-zone-auto", "nhapho-pill-auto", "🤖 HỆ THỐNG TỰ TÍNH"),
        "mixed": ("nhapho-zone-mixed", "nhapho-pill-check", "🤖 TỰ TÍNH + ✍️ CHỌN"),
    }
    cls_box, cls_pill, badge_txt = cfg.get(zone_type, cfg["input"])
    sub_html = f'<span class="nhapho-zone-sub">{subtitle}</span>' if subtitle else ""
    html = (
        f'<div class="nhapho-zone-hdr {cls_box}">'
        f'<div><span class="nhapho-zone-title">{title}</span>{sub_html}</div>'
        f'<span class="nhapho-pill {cls_pill}">{badge_txt}</span>'
        "</div>"
    )
    st.markdown(html, unsafe_allow_html=True)


def compute_prelim_sync_state(
    all_detailed: List[Any],
    draft: Dict[str, Tuple[int, int]],
    applied_snapshot: Dict[str, Tuple[int, int]] | None,
) -> Tuple[bool, int]:
    """
    Xác định trạng thái xác nhận áp dụng sơ bộ tiết diện:
    - Trả về (True, 0) [MÀU XANH] chỉ khi đã bấm Áp dụng (applied_snapshot khác None),
      tập cấu kiện khớp 100%, mọi giá trị trong draft khớp applied_snapshot và khớp mô hình hiện tại.
    - Ngược lại trả về (False, số cấu kiện chờ xác nhận) [MÀU ĐỎ].
    """
    if not all_detailed:
        return True, 0
    if not applied_snapshot:
        return False, len(all_detailed)

    cur_uids = {el.uid for el in all_detailed}
    if set(applied_snapshot.keys()) != cur_uids:
        n_diff = sum(
            1
            for el in all_detailed
            if draft.get(el.uid) != applied_snapshot.get(el.uid)
            or draft.get(el.uid) != (int(el.cur_b_mm), int(el.cur_h_mm))
        )
        return False, max(1, n_diff)

    n_diff = 0
    for el in all_detailed:
        d_val = draft.get(el.uid)
        a_val = applied_snapshot.get(el.uid)
        m_val = (int(el.cur_b_mm), int(el.cur_h_mm))
        if d_val != a_val or d_val != m_val:
            n_diff += 1

    return (n_diff == 0), n_diff


def render_apply_sync_banner(
    is_synced: bool,
    total_count: int,
    n_pending: int,
    has_ever_applied: bool,
) -> None:
    """Hiển thị thanh trạng thái Đỏ (chưa xác nhận / vừa sửa) hoặc Xanh (đã áp dụng đồng bộ)."""
    if total_count <= 0:
        html = (
            '<div class="nhapho-sync-banner nhapho-sync-pending">'
            "<span>🔴 CHƯA CÓ CẤU KIỆN TRONG BẢNG SƠ BỘ TOÀN NHÀ (0 cấu kiện) — vui lòng vẽ Cột, Dầm, Sàn ở các tab trước rồi quay lại áp dụng.</span>"
            "<span>Trạng thái: CHƯA TẠO MÔ HÌNH</span>"
            "</div>"
        )
    elif is_synced:
        html = (
            '<div class="nhapho-sync-banner nhapho-sync-ok">'
            f"<span>🟢 ĐÃ XÁC NHẬN ÁP DỤNG: Toàn bộ {total_count}/{total_count} cấu kiện trong Bảng sơ bộ toàn nhà đang đồng bộ sang Bước 2–6.</span>"
            "<span>Trạng thái: ĐỒNG BỘ</span>"
            "</div>"
        )
    elif not has_ever_applied:
        html = (
            '<div class="nhapho-sync-banner nhapho-sync-pending">'
            f"<span>🔴 CHƯA ÁP DỤNG: Có {total_count} cấu kiện đang ở bản nháp — vui lòng bấm nút màu đỏ bên dưới để xác nhận áp dụng.</span>"
            "<span>Trạng thái: CHỜ ÁP DỤNG</span>"
            "</div>"
        )
    else:
        html = (
            '<div class="nhapho-sync-banner nhapho-sync-pending">'
            f"<span>🔴 CÓ THAY ĐỔI CHƯA XÁC NHẬN: {n_pending}/{total_count} cấu kiện vừa bị thay đổi sau lần áp dụng trước — bấm nút màu đỏ để cập nhật lại.</span>"
            "<span>Trạng thái: CẦN XÁC NHẬN LẠI</span>"
            "</div>"
        )
    st.markdown(html, unsafe_allow_html=True)


def evaluate_size_status(
    chosen_b: int,
    chosen_h: int,
    rec_b: int,
    rec_h: int,
    mode: str = "section",
) -> str:
    """
    Đánh giá nhanh kích thước người dùng chọn so với đề xuất sơ bộ của hệ thống:
    - mode="slab": so sánh chiều dày h (mm)
    - mode="section": so sánh tiết diện b×h (dầm / cột)
    - mode="pile": chosen_b = số cọc, chosen_h = H đài (mm)
    - mode="spread": chosen_b × chosen_h = B × L (móng đơn) hoặc B × H (móng băng)
    """
    if mode == "slab":
        if chosen_h < rec_h:
            return f"⚠️ Nhỏ hơn đề xuất ({chosen_h} < {rec_h})"
        if chosen_h >= rec_h + 30:
            return "ℹ️ Dư so với đề xuất"
        return "✅ Đạt đề xuất"

    if mode == "pile":
        if chosen_b < rec_b or chosen_h < rec_h:
            return "⚠️ Nhỏ hơn đề xuất"
        if chosen_b > rec_b + 1:
            return "ℹ️ Dư số cọc"
        return "✅ Đạt đề xuất"

    if mode == "spread":
        if chosen_b < rec_b or chosen_h < rec_h:
            return "⚠️ Nhỏ hơn đề xuất"
        if (chosen_b * chosen_h) > 1.35 * max(rec_b * rec_h, 1):
            return "ℹ️ Dư kích thước"
        return "✅ Đạt đề xuất"

    # mode == "section" (Dầm / Cột)
    chosen_area = chosen_b * chosen_h
    rec_area = max(rec_b * rec_h, 1)
    if chosen_h < rec_h or chosen_b < rec_b or chosen_area < rec_area:
        return "⚠️ Nhỏ hơn đề xuất"
    if chosen_area > 1.35 * rec_area:
        return "ℹ️ Dư kích thước"
    return "✅ Đạt đề xuất"


def render_action_button_marker(is_done: bool) -> None:
    """Đánh dấu nút tính toán/xuất hồ sơ ngay kế tiếp: Đỏ khi chưa chạy hoặc cũ, Xanh khi đã chạy & đồng bộ."""
    cls = "nhapho-act-done" if is_done else "nhapho-act-todo"
    st.markdown(f'<span class="nhapho-act-marker {cls}"></span>', unsafe_allow_html=True)

