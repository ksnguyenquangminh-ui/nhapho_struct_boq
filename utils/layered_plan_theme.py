"""Chuyển đổi bảng màu Sáng/Tối & bố cục chuẩn CAD (tách từ layered_plan_primitives.py)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import plotly.graph_objects as go

from utils.layered_plan_primitives import (
    CAD_BG,
    CAD_GRID,
    CAD_GRID_FAINT,
    CAD_DIM,
    CAD_TEXT,
    CAD_AXIS_BUBBLE_BG,
    CAD_AXIS_BUBBLE_LINE,
    CAD_COL_FILL,
    CAD_COL_LINE,
    CAD_BEAM_LINE,
    CAD_BEAM_FILL,
    CAD_SLAB_LINE,
    CAD_SLAB_FILL,
    CAD_STAIR_LINE,
    CAD_STAIR_FILL,
    CAD_FOOTING_LINE,
    CAD_FOOTING_FILL,
    CAD_PILE_LINE,
    CAD_TIE_LINE,
    CAD_TIE_FILL,
    CAD_PLINTH_LINE,
    CAD_PLINTH_FILL,
)


_CAD_LIGHT_COLOR_MAP: Dict[str, str] = {
    "#0B0F14": "#FFFFFF",
    "#0B1120": "#FFFFFF",
    "#141B24": "#F1F5F9",
    "#1E293B": "#F8FAFC",
    "#0F172A": "#F8FAFC",
    "#E9ECEF": "#0F172A",
    "#F8F9FA": "#0F172A",
    "#F1F3F5": "#0F172A",
    "#F1F5F9": "#0F172A",
    "#E2E8F0": "#1E293B",
    "#DEE2E6": "#1E293B",
    "#CED4DA": "#334155",
    "#ADB5BD": "#475569",
    "#FFFFFF": "#0F172A",
    "#8FA3BF": "#475569",
    "#74C0FC": "#1D4ED8",
    "#4DABF7": "#1D4ED8",
    "#D0EBFF": "#1E3A8A",
    "#A5D8FF": "#1D4ED8",
    "#E7F5FF": "#1E3A8A",
    "#38BDF8": "#0369A1",
    "#FFD43B": "#B45309",
    "#FFE066": "#92400E",
    "#FFF3BF": "#92400E",
    "#FACC15": "#B45309",
    "#FDE047": "#92400E",
    "#63E6BE": "#115E59",
    "#38D9A9": "#115E59",
    "#96F2D7": "#115E59",
    "#C3FAE8": "#115E59",
    "#E6FCF5": "#115E59",
    "#B2F2BB": "#166534",
    "#8CE99A": "#166534",
    "#69DB7C": "#15803D",
    "#FFA94D": "#C2410C",
    "#FFC078": "#C2410C",
    "#FFD8A8": "#9A3412",
    "#FF8787": "#DC2626",
    "#FFA8A8": "#B91C1C",
    "#FCA5A5": "#B91C1C",
    "#C084FC": "#7E22CE",
    "#D0BFFF": "#6B21A8",
    "#E9D5FF": "#6B21A8",
}


def _parse_css_color(col: str) -> Optional[Tuple[int, int, int, Optional[float]]]:
    """Phân tích chuỗi màu #RGB / #RRGGBB / rgb(...) / rgba(...) thành (r, g, b, alpha|None)."""
    import re as _re

    s = col.strip()
    if s.startswith("#"):
        h = s[1:]
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        if len(h) == 6:
            try:
                return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), None
            except ValueError:
                return None
        if len(h) == 8:
            try:
                return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), round(int(h[6:8], 16) / 255.0, 3)
            except ValueError:
                return None
    m = _re.match(
        r"^rgba?\(\s*([0-9.]+)\s*,\s*([0-9.]+)\s*,\s*([0-9.]+)\s*(?:,\s*([0-9.]+)\s*)?\)$",
        s,
        _re.IGNORECASE,
    )
    if m:
        r = max(0, min(255, int(round(float(m.group(1))))))
        g = max(0, min(255, int(round(float(m.group(2))))))
        b = max(0, min(255, int(round(float(m.group(3))))))
        a = float(m.group(4)) if m.group(4) is not None else None
        return r, g, b, a
    return None


def _rel_luminance(r: int, g: int, b: int) -> float:
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0


def _darken_for_white_bg(r: int, g: int, b: int, alpha: Optional[float], *, target_l: float = 0.30) -> str:
    """Hạ độ sáng màu quá nhạt về mực kỹ thuật đậm trên nền trắng, giữ nguyên hệ màu nhận diện."""
    import colorsys

    h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    if s < 0.16:
        # Tông không sắc (trắng/xám) -> mực đen/xám than kỹ thuật
        nr, ng, nb = (15, 23, 42) if l >= 0.72 else (51, 65, 85)
    else:
        new_l = min(l, target_l)
        new_s = min(0.88, max(s, 0.58))
        fr, fg, fb = colorsys.hls_to_rgb(h, new_l, new_s)
        nr, ng, nb = int(round(fr * 255)), int(round(fg * 255)), int(round(fb * 255))
    if alpha is None:
        return f"#{nr:02X}{ng:02X}{nb:02X}"
    return f"rgba({nr},{ng},{nb},{alpha:.2f})"


def _map_cad_color_to_light(col: Any, *, is_fill: bool = False, is_box: bool = False) -> Any:
    if isinstance(col, (list, tuple)):
        return [_map_cad_color_to_light(c, is_fill=is_fill, is_box=is_box) for c in col]
    if not isinstance(col, str):
        return col
    raw = col.strip()
    if not raw or raw.lower() in ("transparent", "none"):
        return col

    up = raw.upper()
    parsed = _parse_css_color(raw)
    # Giữ nguyên tuyệt đối mọi màu trong suốt hoàn toàn (vd: rgba(0,0,0,0) của nhãn không khung & điểm hover)
    if parsed is not None and parsed[3] is not None and parsed[3] <= 0.01:
        return col

    # 1. Nền hộp chú thích / nhãn (annotation bgcolor) hoặc fill đặc nền tối -> đổi sang nền sáng sạch
    if is_box:
        if parsed is not None:
            r, g, b, a = parsed
            lum = _rel_luminance(r, g, b)
            if lum < 0.32:
                return "rgba(248,250,252,0.95)" if (a is None or a >= 0.65) else "rgba(255,255,255,0.88)"
            if lum > 0.85:
                return "rgba(255,255,255,0.92)"
        return col

    if is_fill:
        if parsed is not None:
            r, g, b, a = parsed
            lum = _rel_luminance(r, g, b)
            # Nền tối đặc (#0B0F14, #141B24, #1E293B...) dùng cho bong bóng trục / tâm lỗ mở
            if (a is None or a >= 0.70) and lum < 0.24:
                return "#FFFFFF" if lum < 0.08 else "#EFF6FF"
            # Fill trong suốt (ô sàn, móng, dầm, giằng móng)
            if a is not None and a < 0.65:
                if lum > 0.82:
                    return f"rgba(15,23,42,{min(0.10, max(0.05, a)):.2f})"
                if lum < 0.18:
                    return "rgba(248,250,252,0.90)"
                return _darken_for_white_bg(r, g, b, min(0.20, max(0.09, a)), target_l=0.40)
            # Fill đặc màu quá nhạt -> hơi dịu xuống để rõ trên nền trắng
            if lum > 0.72:
                return _darken_for_white_bg(r, g, b, a, target_l=0.42)
        if up in ("#0B0F14", "#0B1120"):
            return "#FFFFFF"
        if up in ("#141B24", "#1E293B"):
            return "#EFF6FF"
        return col

    # 2. Nét vẽ & Chữ (stroke / text / annotation font) -> luôn đảm bảo độ tương phản cao trên nền trắng
    if up in _CAD_LIGHT_COLOR_MAP:
        return _CAD_LIGHT_COLOR_MAP[up]
    if parsed is not None:
        r, g, b, a = parsed
        lum = _rel_luminance(r, g, b)
        # Nét lưới mờ (rgba nhạt có alpha thấp) -> giữ nét mảnh xám xanh vừa mắt
        if a is not None and a <= 0.45:
            if lum > 0.45:
                return f"rgba(100,116,139,{max(0.28, min(0.55, a + 0.12)):.2f})"
            return col
        # Mọi chữ / nét có độ sáng > 0.36 trên nền trắng -> tự hạ sáng về mực đậm sắc nét
        if lum > 0.36:
            return _darken_for_white_bg(r, g, b, a, target_l=0.30)
    return col


def apply_cad_light_theme(fig: go.Figure) -> go.Figure:
    """Chuyển bản vẽ CAD 2D nền tối sang nền trắng kỹ thuật độ tương phản cao (chuẩn in ấn / Light Mode)."""
    fig.update_layout(
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        title_font_color="#0F172A",
        hoverlabel=dict(
            bgcolor="#FFFFFF",
            bordercolor="#2563EB",
            font=dict(color="#0F172A", size=12, family="Consolas, Segoe UI, sans-serif"),
            align="left",
        ),
        legend=dict(
            bgcolor="rgba(255,255,255,0.95)",
            bordercolor="#CBD5E1",
            borderwidth=1,
            font=dict(color="#0F172A", size=11),
        ),
    )
    for tr in fig.data or []:
        if hasattr(tr, "fillcolor") and getattr(tr, "fillcolor", None):
            tr.fillcolor = _map_cad_color_to_light(tr.fillcolor, is_fill=True)
        if hasattr(tr, "line") and tr.line is not None and getattr(tr.line, "color", None):
            tr.line.color = _map_cad_color_to_light(tr.line.color)
        if hasattr(tr, "marker") and tr.marker is not None:
            if getattr(tr.marker, "color", None):
                tr.marker.color = _map_cad_color_to_light(tr.marker.color, is_fill=True)
            if getattr(tr.marker, "line", None) is not None and getattr(tr.marker.line, "color", None):
                tr.marker.line.color = _map_cad_color_to_light(tr.marker.line.color)
        if hasattr(tr, "textfont") and tr.textfont is not None and getattr(tr.textfont, "color", None):
            tr.textfont.color = _map_cad_color_to_light(tr.textfont.color)

    for sh in fig.layout.shapes or []:
        if getattr(sh, "fillcolor", None):
            sh.fillcolor = _map_cad_color_to_light(sh.fillcolor, is_fill=True)
        if getattr(sh, "line", None) is not None and getattr(sh.line, "color", None):
            sh.line.color = _map_cad_color_to_light(sh.line.color)

    for ann in fig.layout.annotations or []:
        orig_bg = getattr(ann, "bgcolor", None)
        parsed_bg = _parse_css_color(str(orig_bg)) if orig_bg else None
        has_visible_bg = bool(
            orig_bg
            and str(orig_bg).strip().lower() not in ("transparent", "none")
            and not (parsed_bg is not None and parsed_bg[3] is not None and parsed_bg[3] <= 0.01)
        )
        is_paper_note = str(getattr(ann, "xref", "") or "") == "paper"

        if has_visible_bg:
            if is_paper_note:
                # Chỉ giữ hộp sáng gọn cho khung ghi chú tổng (góc trên phải xref='paper')
                ann.bgcolor = _map_cad_color_to_light(str(orig_bg), is_box=True)
                if parsed_bg is not None and _rel_luminance(*parsed_bg[:3]) < 0.32 and not getattr(ann, "bordercolor", None):
                    ann.bordercolor = "#94A3B8"
                    ann.borderwidth = max(1, int(getattr(ann, "borderwidth", 1) or 1))
            else:
                # Nhãn cấu kiện trên bản vẽ: KHÔNG đóng khung, KHÔNG nền đặc
                ann.bgcolor = None
                ann.bordercolor = None
                ann.borderwidth = 0
        elif not is_paper_note:
            ann.bgcolor = None
            ann.bordercolor = None
            ann.borderwidth = 0

        if getattr(ann, "font", None) is not None and getattr(ann.font, "color", None):
            ann.font.color = _map_cad_color_to_light(ann.font.color)
        elif has_visible_bg and is_paper_note:
            ann.font = dict(color="#0F172A")
        if getattr(ann, "bordercolor", None):
            ann.bordercolor = _map_cad_color_to_light(ann.bordercolor)

    return fig


def _resolve_cad_dark_bg() -> bool:
    """Đọc trạng thái nền bản vẽ hiện hành (an toàn cả ngoài phiên Streamlit)."""
    try:
        import streamlit as _st
        if "plan_dark_bg" in _st.session_state:
            return bool(_st.session_state["plan_dark_bg"])
        from ui.ui_theme_css import is_light_theme
        return not is_light_theme()
    except Exception:
        return True


def _apply_cad_layout(fig: go.Figure, title: str, bounds: Tuple[float, float, float, float], height: int = 560, show_legend: bool = False, dark_bg: Optional[bool] = None) -> go.Figure:
    fig = _apply_cad_layout_dark(fig, title, bounds, height=height, show_legend=show_legend)
    if not (_resolve_cad_dark_bg() if dark_bg is None else bool(dark_bg)):
        apply_cad_light_theme(fig)
    return fig


def _apply_cad_layout_dark(
    fig: go.Figure,
    title: str,
    bounds: Tuple[float, float, float, float],
    height: int = 560,
    show_legend: bool = False,
) -> go.Figure:
    x0, x1, y0, y1 = bounds
    fig.update_layout(
        title=dict(
            text=title,
            x=0.02,
            y=0.97,
            font=dict(size=14, color="#E9ECEF", family="Consolas, Segoe UI, sans-serif"),
        ),
        paper_bgcolor=CAD_BG,
        plot_bgcolor=CAD_BG,
        height=height,
        margin=dict(l=16, r=16, t=48, b=16),
        hovermode="closest",
        hoverdistance=36,
        hoverlabel=dict(
            bgcolor="#141B24",
            bordercolor="#74C0FC",
            font=dict(color="#F8F9FA", size=12, family="Consolas, Segoe UI, sans-serif"),
            align="left",
        ),
        showlegend=show_legend,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=-0.06,
            xanchor="center",
            x=0.5,
            bgcolor="rgba(11,15,20,0.85)",
            font=dict(color="#DEE2E6", size=11),
        ),
        xaxis=dict(
            range=[x0, x1],
            showgrid=False,
            zeroline=False,
            showticklabels=False,
            fixedrange=False,
        ),
        yaxis=dict(
            range=[y0, y1],
            scaleanchor="x",
            scaleratio=1,
            showgrid=False,
            zeroline=False,
            showticklabels=False,
            fixedrange=False,
        ),
    )
    return fig
