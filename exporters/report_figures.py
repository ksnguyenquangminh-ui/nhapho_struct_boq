"""
Sinh hình vẽ kỹ thuật độ phân giải cao (PNG, khử răng cưa 2x bằng Pillow — có sẵn cùng Streamlit)
để nhúng trực tiếp vào Thuyết minh tính toán kết cấu Word (.docx):
1. Mặt bằng kết cấu Lưới trục – Cột – Dầm – Ban công – Cầu thang (kích thước mm).
2. Biểu đồ Bao Mô-men uốn khung phẳng 2D (7 tổ hợp TTGH1).
3. Mặt cắt dọc bố trí cốt thép Dầm liên tục nhiều nhịp (hoặc Dầm đơn).
4. Biểu đồ Tương tác N - Mx & N - My kiểm tra Cột lệch tâm xiên 2 phương.
"""

import io
import logging
import os
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from core.design.advanced_tcvn_checks import check_column_biaxial_tcvn5574
from core.design.continuous_beam_design import group_beam_lines
from models.project_model import ProjectInfo, make_column_axis_id

logger = logging.getLogger(__name__)


def _load_font(size_px: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = (
        [
            r"C:\Windows\Fonts\arialbd.ttf",
            r"C:\Windows\Fonts\timesbd.ttf",
            r"C:\Windows\Fonts\segoeuib.ttf",
            r"C:\Windows\Fonts\DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            r"C:\Windows\Fonts\arial.ttf",
            r"C:\Windows\Fonts\times.ttf",
            r"C:\Windows\Fonts\segoeui.ttf",
            r"C:\Windows\Fonts\DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for path in candidates:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size=size_px)
            except Exception as exc:
                logger.debug("Không thể nạp font '%s' cho hình minh họa (%s); thử font kế tiếp.", path, exc)
    return ImageFont.load_default()


def _finish_png(img_2x: Image.Image, out_w: int, out_h: int) -> bytes:
    resized = img_2x.resize((out_w, out_h), resample=Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    resized.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _draw_centered_text(draw: ImageDraw.ImageDraw, x: float, y: float, text: str, font, fill: str) -> None:
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text((x - tw / 2.0, y - th / 2.0), text, font=font, fill=fill)


def _draw_dashed_line(draw: ImageDraw.ImageDraw, p0: Tuple[float, float], p1: Tuple[float, float], fill: str, width: int = 2, dash: int = 18, gap: int = 10) -> None:
    x0, y0 = p0
    x1, y1 = p1
    dist = float(np.hypot(x1 - x0, y1 - y0))
    if dist <= 1.0:
        return
    ux, uy = (x1 - x0) / dist, (y1 - y0) / dist
    cur = 0.0
    while cur < dist:
        nxt = min(cur + dash, dist)
        draw.line([(x0 + ux * cur, y0 + uy * cur), (x0 + ux * nxt, y0 + uy * nxt)], fill=fill, width=width)
        cur += dash + gap


# ==============================================================================
# HÌNH 1: MẶT BẰNG KẾT CẤU LƯỚI TRỤC – CỘT – DẦM – BAN CÔNG – CẦU THANG
# ==============================================================================
def render_structural_plan_png(info: ProjectInfo) -> bytes:
    from utils.perf_cache import cached_structural_plan_png

    return cached_structural_plan_png(info, _render_structural_plan_png_impl)


def _render_structural_plan_png_impl(info: ProjectInfo) -> bytes:
    W, H = 2200, 1280
    img = Image.new("RGB", (W, H), "#FFFFFF")
    draw = ImageDraw.Draw(img)
    f_title = _load_font(34, bold=True)
    f_lbl = _load_font(22, bold=True)
    f_sm = _load_font(20, bold=False)

    info.ensure_story_layouts()
    xs = info.grid.x_coords_m
    ys = info.grid.y_coords_m
    max_x, max_y = xs[-1], ys[-1]
    s_i = min(1, len(info.stories) - 1) if info.stories else 0
    story = info.stories[s_i] if info.stories else None
    fc = max(0.0, float(story.front_cantilever_m)) if story else 0.0
    rc = max(0.0, float(story.rear_cantilever_m)) if story else 0.0
    lc = max(0.0, float(getattr(story, "left_cantilever_m", 0.0) or 0.0)) if story else 0.0
    rrc = max(0.0, float(getattr(story, "right_cantilever_m", 0.0) or 0.0)) if story else 0.0

    # Vẽ xoay ngang (trục Y dài nằm ngang cho hợp khổ ngang trang Word A4!)
    x_min_m, x_max_m = -lc, max_x + rrc
    y_min_m, y_max_m = -fc, max_y + rc
    span_u = max(y_max_m - y_min_m, 2.0)
    span_v = max(x_max_m - x_min_m, 2.0)

    ml, mr, mt, mb = 210, 190, 165, 195
    scale = min((W - ml - mr) / span_u, (H - mt - mb) / span_v)
    ox = ml + ((W - ml - mr) - span_u * scale) / 2.0
    oy = mt + ((H - mt - mb) - span_v * scale) / 2.0

    def pt(xm: float, ym: float) -> Tuple[float, float]:
        # ym -> ngang phải, xm -> dọc lên trên (mặt tiền ở bên trái)
        return ox + (ym - y_min_m) * scale, oy + (x_max_m - xm) * scale

    _draw_centered_text(
        draw,
        W / 2.0,
        54,
        f"MẶT BẰNG KẾT CẤU ĐIỂN HÌNH — {info.project_name.upper()} ({max_x:.2f}m × {max_y:.2f}m)",
        f_title,
        "#0F172A",
    )

    # Sàn & ban công 4 phía nền nhạt
    p_a, p_b = pt(max_x, 0.0), pt(0.0, max_y)
    draw.rectangle([p_a[0], p_a[1], p_b[0], p_b[1]], fill="#EFF6FF", outline="#94A3B8", width=2)
    if fc > 0.05:
        q0, q1 = pt(max_x, -fc), pt(0.0, 0.0)
        draw.rectangle([q0[0], q0[1], q1[0], q1[1]], fill="#FEF3C7", outline="#D97706", width=3)
        _draw_centered_text(draw, 0.5 * (q0[0] + q1[0]), 0.5 * (q0[1] + q1[1]), f"BC trước\n{fc:.2f}m", f_sm, "#92400E")
    if rc > 0.05:
        q0, q1 = pt(max_x, max_y), pt(0.0, max_y + rc)
        draw.rectangle([q0[0], q0[1], q1[0], q1[1]], fill="#FEF3C7", outline="#D97706", width=3)
        _draw_centered_text(draw, 0.5 * (q0[0] + q1[0]), 0.5 * (q0[1] + q1[1]), f"BC sau\n{rc:.2f}m", f_sm, "#92400E")
    if lc > 0.05:
        q0, q1 = pt(0.0, 0.0), pt(-lc, max_y)
        draw.rectangle([q0[0], q0[1], q1[0], q1[1]], fill="#FEF3C7", outline="#D97706", width=3)
        _draw_centered_text(draw, 0.5 * (q0[0] + q1[0]), 0.5 * (q0[1] + q1[1]), f"BC trái {lc:.2f}m", f_sm, "#92400E")
    if rrc > 0.05:
        q0, q1 = pt(max_x + rrc, 0.0), pt(max_x, max_y)
        draw.rectangle([q0[0], q0[1], q1[0], q1[1]], fill="#FEF3C7", outline="#D97706", width=3)
        _draw_centered_text(draw, 0.5 * (q0[0] + q1[0]), 0.5 * (q0[1] + q1[1]), f"BC phải {rrc:.2f}m", f_sm, "#92400E")

    # Lỗ mở giếng trời bán phần (slab_openings)
    if story is not None:
        for _op in getattr(story, "slab_openings", None) or []:
            _ox0 = float(_op.get("x0_m", 0.0) if isinstance(_op, dict) else getattr(_op, "x0_m", 0.0))
            _oy0 = float(_op.get("y0_m", 0.0) if isinstance(_op, dict) else getattr(_op, "y0_m", 0.0))
            _ox1 = float(_op.get("x1_m", 0.0) if isinstance(_op, dict) else getattr(_op, "x1_m", 0.0))
            _oy1 = float(_op.get("y1_m", 0.0) if isinstance(_op, dict) else getattr(_op, "y1_m", 0.0))
            if _ox1 > _ox0 + 0.05 and _oy1 > _oy0 + 0.05:
                oq0, oq1 = pt(_ox1, _oy0), pt(_ox0, _oy1)
                draw.rectangle([oq0[0], oq0[1], oq1[0], oq1[1]], fill="#FFFFFF", outline="#64748B", width=3)
                draw.line([(oq0[0], oq0[1]), (oq1[0], oq1[1])], fill="#94A3B8", width=2)
                draw.line([(oq0[0], oq1[1]), (oq1[0], oq0[1])], fill="#94A3B8", width=2)
                _draw_centered_text(draw, 0.5 * (oq0[0] + oq1[0]), 0.5 * (oq0[1] + oq1[1]), "GIẾNG TRỜI", f_sm, "#475569")

    # Ô cầu thang
    if story is not None and info.stairwell.enabled:
        s_i = min(1, len(info.stories) - 1)
        sw_r = info.get_stairwell_rect_in_bay(s_i, info.stairwell.bay_ix, info.stairwell.bay_iy)
        if sw_r is not None:
            sx0, sy0, sx1, sy1 = sw_r
            q0, q1 = pt(sx1, sy0), pt(sx0, sy1)
            draw.rectangle([q0[0], q0[1], q1[0], q1[1]], fill="#F3E8FF", outline="#7E22CE", width=3)
            for t in np.linspace(q0[0] + 18, q1[0] - 18, 7):
                draw.line([(float(t), q0[1] + 6), (float(t), q1[1] - 6)], fill="#9333EA", width=2)
            _draw_centered_text(draw, 0.5 * (q0[0] + q1[0]), 0.5 * (q0[1] + q1[1]), "THANG", f_lbl, "#581C87")

    # Vách chắn đất tầng hầm / bán hầm — mép ngoài nằm gọn trong biên lưới trục [0..W]×[0..L], dày tw ăn vào trong
    if getattr(info, "basement", None) is not None and info.basement.enabled:
        _tw_png = max(0.20, float(getattr(info.basement, "wall_thick_mm", 250) or 250) / 1000.0)
        _bw0, _bw1 = pt(max_x, 0.0), pt(0.0, max_y)
        draw.rectangle([_bw0[0], _bw0[1], _bw1[0], _bw1[1]], outline="#0F766E", width=5)
        if max_x > 2.0 * _tw_png and max_y > 2.0 * _tw_png:
            _bi0, _bi1 = pt(max_x - _tw_png, _tw_png), pt(_tw_png, max_y - _tw_png)
            draw.rectangle([_bi0[0], _bi0[1], _bi1[0], _bi1[1]], outline="#0F766E", width=2)
        _draw_centered_text(
            draw,
            0.5 * (_bw0[0] + _bw1[0]),
            _bw0[1] - 18,
            f"Vách chắn đất hầm d={int(round(_tw_png * 1000))}mm (chôn -{info.basement.buried_depth_m:.2f}m)",
            f_sm,
            "#0F766E",
        )

    if getattr(info, "elevator", None) is not None and info.elevator.enabled and info.stories:
        _ev_r = info.get_elevator_rect_in_bay(0)
        if _ev_r is not None:
            _ex0, _ey0, _ex1, _ey1 = _ev_r
            _eq0, _eq1 = pt(_ex1, _ey0), pt(_ex0, _ey1)
            _is_ev_core = str(getattr(info.elevator, "shaft_type", "") or "") == "vach_btct"
            draw.rectangle(
                [_eq0[0], _eq0[1], _eq1[0], _eq1[1]],
                fill="#E0F2FE" if _is_ev_core else "#ECFEFF",
                outline="#0369A1" if _is_ev_core else "#0891B2",
                width=6 if _is_ev_core else 3,
            )
            draw.line([(_eq0[0], _eq0[1]), (_eq1[0], _eq1[1])], fill="#0284C7", width=2)
            draw.line([(_eq0[0], _eq1[1]), (_eq1[0], _eq0[1])], fill="#0284C7", width=2)
            _ev_lbl = "THANG MÁY\n(Lõi vách BTCT)" if _is_ev_core else "THANG MÁY"
            _draw_centered_text(draw, 0.5 * (_eq0[0] + _eq1[0]), 0.5 * (_eq0[1] + _eq1[1]), _ev_lbl, f_sm, "#0C4A6E")

    # Đường trục chấm gạch & vòng tròn trục
    r_b = 26
    for y_m, yl in zip(ys, info.grid.y_labels):
        p_top = pt(max_x, y_m)
        p_bot = pt(0.0, y_m)
        _draw_dashed_line(draw, (p_top[0], p_top[1] - 60), (p_bot[0], p_bot[1] + 60), "#DC2626", width=2)
        cy_b = p_top[1] - 60 - r_b
        draw.ellipse([p_top[0] - r_b, cy_b - r_b, p_top[0] + r_b, cy_b + r_b], outline="#B91C1C", width=3, fill="#FFFFFF")
        _draw_centered_text(draw, p_top[0], cy_b, str(yl), f_lbl, "#B91C1C")

    for x_m, xl in zip(xs, info.grid.x_labels):
        p_l = pt(x_m, y_min_m)
        p_r = pt(x_m, y_max_m)
        _draw_dashed_line(draw, (p_l[0] - 60, p_l[1]), (p_r[0] + 60, p_r[1]), "#DC2626", width=2)
        cx_b = p_l[0] - 60 - r_b
        draw.ellipse([cx_b - r_b, p_l[1] - r_b, cx_b + r_b, p_l[1] + r_b], outline="#B91C1C", width=3, fill="#FFFFFF")
        _draw_centered_text(draw, cx_b, p_l[1], str(xl), f_lbl, "#B91C1C")

    # Dầm 2 nét (đỏ = dầm chính X, xanh = dầm dọc Y, cam = dầm phụ DP)
    if story is not None:
        for bm in story.beams:
            if not bm.active:
                continue
            p0 = pt(bm.x1_m, bm.y1_m)
            p1 = pt(bm.x2_m, bm.y2_m)
            col_b = "#D97706" if bm.is_secondary else ("#B91C1C" if bm.beam_type == "Dầm chính" else "#1D4ED8")
            draw.line([p0, p1], fill=col_b, width=6 if not bm.is_secondary else 4)

    # Cột tô đen tại các giao trục hoạt động theo đúng tầng s_i (khử cột bỏ độc lập từng tầng)
    for x_m, xl in zip(xs, info.grid.x_labels):
        for y_m, yl in zip(ys, info.grid.y_labels):
            ax = make_column_axis_id(xl, yl)
            if hasattr(info, "is_column_active") and not info.is_column_active(ax, story_index=s_i):
                continue
            cx, cy = pt(x_m, y_m)
            draw.rectangle([cx - 12, cy - 12, cx + 12, cy + 12], fill="#0F172A", outline="#FFFFFF", width=2)

    # Kích thước nhịp (mm) phía dưới & bên phải
    y_dim = pt(0.0, 0.0)[1] + 95
    for j, sp in enumerate(info.grid.y_spans_m):
        u0, _ = pt(0.0, ys[j])
        u1, _ = pt(0.0, ys[j + 1])
        draw.line([(u0, y_dim), (u1, y_dim)], fill="#334155", width=2)
        draw.line([(u0, y_dim - 10), (u0, y_dim + 10)], fill="#334155", width=2)
        draw.line([(u1, y_dim - 10), (u1, y_dim + 10)], fill="#334155", width=2)
        _draw_centered_text(draw, 0.5 * (u0 + u1), y_dim + 26, f"{int(round(sp * 1000))}", f_lbl, "#0F172A")

    x_dim = pt(0.0, y_max_m)[0] + 95
    for i, sp in enumerate(info.grid.x_spans_m):
        _, v0 = pt(xs[i], y_max_m)
        _, v1 = pt(xs[i + 1], y_max_m)
        draw.line([(x_dim, v0), (x_dim, v1)], fill="#334155", width=2)
        draw.line([(x_dim - 10, v0), (x_dim + 10, v0)], fill="#334155", width=2)
        draw.line([(x_dim - 10, v1), (x_dim + 10, v1)], fill="#334155", width=2)
        _draw_centered_text(draw, x_dim + 46, 0.5 * (v0 + v1), f"{int(round(sp * 1000))}", f_lbl, "#0F172A")

    return _finish_png(img, 1100, 640)


# ==============================================================================
# HÌNH 2: BIỂU ĐỒ BAO MÔ-MEN UỐN KHUNG PHẲNG 2D (7 TỔ HỢP TTGH1)
# ==============================================================================
def render_frame_moment_envelope_png(bundle: Any) -> Optional[bytes]:
    from utils.perf_cache import cached_frame_moment_envelope_png

    return cached_frame_moment_envelope_png(bundle, _render_frame_moment_envelope_png_impl)


def _render_frame_moment_envelope_png_impl(bundle: Any) -> Optional[bytes]:
    if bundle is None or not getattr(bundle, "combo_solutions", None):
        return None
    W, H = 2200, 1400
    img = Image.new("RGB", (W, H), "#FFFFFF")
    draw = ImageDraw.Draw(img)
    f_title = _load_font(32, bold=True)
    f_val = _load_font(20, bold=True)

    node_map = {n.id: n for n in bundle.nodes}
    sols = list(bundle.combo_solutions.values())
    max_x = max((n.x_m for n in bundle.nodes), default=4.5)
    min_y = min((n.y_m for n in bundle.nodes), default=0.0)
    max_y = max((n.y_m for n in bundle.nodes), default=10.0)
    span_y = max(max_y - min_y, 1.0)
    ref_dim = max(max_x, span_y, 1.0)

    env_cache: Dict[str, Tuple[List[float], List[float], List[float]]] = {}
    all_abs: List[float] = []
    for m in bundle.members:
        xs = sols[0].member_forces[m.id].x_pts
        n_pts = len(xs)
        hi = [-1e12] * n_pts
        lo = [1e12] * n_pts
        for sol in sols:
            pts_m = sol.member_forces[m.id].M_pts
            for k in range(n_pts):
                hi[k] = max(hi[k], pts_m[k])
                lo[k] = min(lo[k], pts_m[k])
        env_cache[m.id] = (xs, hi, lo)
        all_abs.extend(abs(v) for v in hi)
        all_abs.extend(abs(v) for v in lo)

    max_val = max(all_abs) if all_abs and max(all_abs) > 1e-6 else 1.0
    diag_scale = (0.14 * ref_dim) / max_val

    pad_m = ref_dim * 0.22
    ml, mr, mt, mb = 150, 150, 130, 110
    sc = min((W - ml - mr) / (max_x + 2 * pad_m), (H - mt - mb) / (span_y + 1.6 * pad_m))
    ox = ml + ((W - ml - mr) - (max_x + 2 * pad_m) * sc) / 2.0 + pad_m * sc
    oy = H - mb - 0.55 * pad_m * sc + min_y * sc

    def pt(xm: float, ym: float) -> Tuple[float, float]:
        return ox + xm * sc, oy - ym * sc

    ttl = getattr(bundle, "frame_title", "Khung phẳng 2D")
    _draw_centered_text(draw, W / 2.0, 52, f"BIỂU ĐỒ BAO MÔ-MEN UỐN M (kN·m) — {ttl} ({len(sols)} TỔ HỢP TTGH1)", f_title, "#0F172A")
    if min_y < -1e-3:
        p0_g = pt(-0.35 * pad_m, 0.0)
        p1_g = pt(max_x + 0.35 * pad_m, 0.0)
        _draw_dashed_line(draw, p0_g, p1_g, fill="#64748B", width=2, dash=14, gap=8)
        _draw_centered_text(draw, p1_g[0] - 120, p1_g[1] - 18, "Cốt ±0.00 (Đà kiềng)", f_val, "#475569")

    for m in bundle.members:
        ni, nj = node_map[m.node_i], node_map[m.node_j]
        dx, dy = nj.x_m - ni.x_m, nj.y_m - ni.y_m
        L = float(np.hypot(dx, dy))
        if L <= 1e-6:
            continue
        c, s = dx / L, dy / L
        nx_d, ny_d = s, -c  # Vẽ căng thớ dưới về phía dưới

        xs_m, hi, lo = env_cache[m.id]
        base = [(ni.x_m + c * x, ni.y_m + s * x) for x in xs_m]
        p_hi = [pt(bx + nx_d * v * diag_scale, by + ny_d * v * diag_scale) for (bx, by), v in zip(base, hi)]
        p_lo = [pt(bx + nx_d * v * diag_scale, by + ny_d * v * diag_scale) for (bx, by), v in zip(base, lo)]

        poly = p_hi + p_lo[::-1]
        if len(poly) >= 3:
            draw.polygon(poly, fill="#FEE2E2")
        draw.line(p_hi, fill="#DC2626", width=3)
        draw.line(p_lo, fill="#1D4ED8", width=3)
        draw.line([pt(ni.x_m, ni.y_m), pt(nj.x_m, nj.y_m)], fill="#0F172A", width=6)

        i_max = int(np.argmax(hi))
        i_min = int(np.argmin(lo))
        if abs(hi[i_max]) > 1.5:
            _draw_centered_text(draw, p_hi[i_max][0], p_hi[i_max][1] + 16, f"{hi[i_max]:.1f}", f_val, "#B91C1C")
        if abs(lo[i_min]) > 1.5 and abs(lo[i_min] - hi[i_max]) > 2.0:
            _draw_centered_text(draw, p_lo[i_min][0], p_lo[i_min][1] - 18, f"{lo[i_min]:.1f}", f_val, "#1D4ED8")

    # Ngàm chân cột
    for n in bundle.nodes:
        if any(n.restraints):
            px, py = pt(n.x_m, n.y_m)
            draw.polygon([(px, py), (px - 22, py + 28), (px + 22, py + 28)], fill="#0F172A")

    return _finish_png(img, 1100, 700)


# ==============================================================================
# HÌNH 3: MẶT CẮT DỌC DẦM LIÊN TỤC NHIỀU NHỊP (HOẶC DẦM ĐƠN ĐIỂN HÌNH)
# ==============================================================================
def render_beam_elevation_png(info: ProjectInfo, beam_results: List[Dict[str, Any]]) -> Optional[bytes]:
    from utils.perf_cache import cached_beam_elevation_png

    return cached_beam_elevation_png(info, beam_results, _render_beam_elevation_png_impl)


def _render_beam_elevation_png_impl(info: ProjectInfo, beam_results: List[Dict[str, Any]]) -> Optional[bytes]:
    if not beam_results:
        return None
    lines = group_beam_lines(info, beam_results)
    cont_lines = [ln for ln in lines if ln["is_continuous"]]
    chosen = max(cont_lines, key=lambda ln: (ln["n_spans"], ln["total_length_m"])) if cont_lines else lines[0]
    spans = chosen["spans"]
    n_sp = len(spans)

    W, H = 2200, 960
    img = Image.new("RGB", (W, H), "#FFFFFF")
    draw = ImageDraw.Draw(img)
    f_title = _load_font(30, bold=True)
    f_lbl = _load_font(21, bold=True)
    f_sm = _load_font(19, bold=False)

    spans_L = [max(1.2, float(sp.get("span_m", 4.0) or 4.0)) for sp in spans]
    cw_m = 0.35
    tot_m = sum(spans_L) + (n_sp + 1) * cw_m

    ml, mr = 110, 110
    sc_x = (W - ml - mr) / tot_m
    y_top = 340.0
    h_vis = 240.0
    y_bot = y_top + h_vis

    hdr = (
        f"MẶT CẮT DỌC DẦM LIÊN TỤC ({n_sp} NHỊP) — {chosen['axis_name']} ({chosen['story_name']})"
        if n_sp >= 2
        else f"MẶT CẮT DỌC DẦM ĐƠN ĐIỂN HÌNH — {spans[0]['beam_id']} ({spans[0]['story_name']})"
    )
    _draw_centered_text(draw, W / 2.0, 48, hdr, f_title, "#0F172A")

    col_x0, col_x1, sp_x0, sp_x1 = [], [], [], []
    cur = float(ml)
    for k in range(n_sp):
        col_x0.append(cur)
        col_x1.append(cur + cw_m * sc_x)
        sp_x0.append(cur + cw_m * sc_x)
        sp_x1.append(cur + (cw_m + spans_L[k]) * sc_x)
        cur += (cw_m + spans_L[k]) * sc_x
    col_x0.append(cur)
    col_x1.append(cur + cw_m * sc_x)

    # Cột đỡ
    sup_names = [str(spans[0].get("left_support_name", "G1"))] + [str(sp.get("right_support_name", f"G{i+2}")) for i, sp in enumerate(spans)]
    for ci in range(n_sp + 1):
        draw.rectangle([col_x0[ci], y_top - 130, col_x1[ci], y_bot + 130], fill="#E2E8F0", outline="#334155", width=3)
        _draw_centered_text(draw, 0.5 * (col_x0[ci] + col_x1[ci]), y_top - 165, sup_names[ci], f_lbl, "#1E293B")

    # Thân dầm, cốt đai & tăng cường nhịp
    for k, sp in enumerate(spans):
        draw.rectangle([sp_x0[k], y_top, sp_x1[k], y_bot], fill="#F8FAFC", outline="#0F172A", width=3)
        # Cốt đai minh họa
        l4_px = (sp_x1[k] - sp_x0[k]) * 0.25
        for xv in np.linspace(sp_x0[k] + 14, sp_x0[k] + l4_px, 6):
            draw.line([(float(xv), y_top + 22), (float(xv), y_bot - 22)], fill="#3B82F6", width=2)
        for xv in np.linspace(sp_x0[k] + l4_px + 30, sp_x1[k] - l4_px - 30, 5):
            draw.line([(float(xv), y_top + 22), (float(xv), y_bot - 22)], fill="#3B82F6", width=2)
        for xv in np.linspace(sp_x1[k] - l4_px, sp_x1[k] - 14, 6):
            draw.line([(float(xv), y_top + 22), (float(xv), y_bot - 22)], fill="#3B82F6", width=2)

        bm = sp.get("bot_mid", {})
        if int(bm.get("add_count", 0)) > 0 and int(bm.get("add_diam_mm", 0)) > 0:
            xa = sp_x0[k] + 0.125 * (sp_x1[k] - sp_x0[k])
            xb = sp_x1[k] - 0.125 * (sp_x1[k] - sp_x0[k])
            draw.line([(xa, y_bot - 58), (xb, y_bot - 58)], fill="#EA580C", width=6)
            _draw_centered_text(draw, 0.5 * (xa + xb), y_bot + 42, f"+{bm['add_count']}Ø{bm['add_diam_mm']}", f_lbl, "#C2410C")

        _draw_centered_text(
            draw,
            0.5 * (sp_x0[k] + sp_x1[k]),
            y_bot + 165,
            f"{sp['beam_id']} ({sp['b_mm']}×{sp['h_mm']}) • L={spans_L[k]:.2f}m • {sp['shear']['label']}",
            f_sm,
            "#0F172A",
        )

    # Thép trên & dưới chạy suốt toàn tuyến (mỏ 90° ở 2 gối biên)
    t_mc, t_md = int(spans[0]["top_left"].get("main_count", 2)), int(spans[0]["top_left"].get("main_diam_mm", 16))
    b_mc, b_md = int(spans[0]["bot_mid"].get("main_count", 2)), int(spans[0]["bot_mid"].get("main_diam_mm", 16))
    x_l_in, x_r_in = col_x0[0] + 12, col_x1[n_sp] - 12
    draw.line([(x_l_in, y_top + 115), (x_l_in, y_top + 28), (x_r_in, y_top + 28), (x_r_in, y_top + 115)], fill="#DC2626", width=7)
    draw.line([(x_l_in, y_bot - 110), (x_l_in, y_bot - 28), (x_r_in, y_bot - 28), (x_r_in, y_bot - 110)], fill="#DC2626", width=7)

    # Thép tăng cường gối biên & gối giữa xuyên cột
    tl0 = spans[0]["top_left"]
    if int(tl0.get("add_count", 0)) > 0 and int(tl0.get("add_diam_mm", 0)) > 0:
        xe = sp_x0[0] + (sp_x1[0] - sp_x0[0]) / 3.0
        draw.line([(x_l_in + 10, y_top + 125), (x_l_in + 10, y_top + 60), (xe, y_top + 60)], fill="#EA580C", width=6)
        _draw_centered_text(draw, 0.5 * (sp_x0[0] + xe), y_top - 45, f"+{tl0['add_count']}Ø{tl0['add_diam_mm']}", f_lbl, "#C2410C")

    for k in range(1, n_sp):
        zs = spans[k]["top_left"]
        if int(zs.get("add_count", 0)) > 0 and int(zs.get("add_diam_mm", 0)) > 0:
            xs_s = sp_x1[k - 1] - (sp_x1[k - 1] - sp_x0[k - 1]) / 3.0
            xe_s = sp_x0[k] + (sp_x1[k] - sp_x0[k]) / 3.0
            draw.line([(xs_s, y_top + 60), (xe_s, y_top + 60)], fill="#EA580C", width=6)
            _draw_centered_text(draw, 0.5 * (col_x0[k] + col_x1[k]), y_top - 52, f"Gối giữa +{zs['add_count']}Ø{zs['add_diam_mm']}", f_lbl, "#C2410C")

    trn = spans[-1]["top_right"]
    if int(trn.get("add_count", 0)) > 0 and int(trn.get("add_diam_mm", 0)) > 0:
        xs_e = sp_x1[-1] - (sp_x1[-1] - sp_x0[-1]) / 3.0
        draw.line([(xs_e, y_top + 60), (x_r_in - 10, y_top + 60), (x_r_in - 10, y_top + 125)], fill="#EA580C", width=6)
        _draw_centered_text(draw, 0.5 * (xs_e + sp_x1[-1]), y_top - 45, f"+{trn['add_count']}Ø{trn['add_diam_mm']}", f_lbl, "#C2410C")

    _draw_centered_text(
        draw,
        W / 2.0,
        H - 58,
        f"Thép chạy suốt toàn tuyến: Trên {t_mc}Ø{t_md} • Dưới {b_mc}Ø{b_md} | Gối giữa cắt L/3 xuyên cột • Nối chồng đúng vùng TCVN 5574:2018",
        f_lbl,
        "#334155",
    )
    return _finish_png(img, 1100, 480)


# ==============================================================================
# HÌNH 4: BIỂU ĐỒ TƯƠNG TÁC N - Mx & N - My CỘT BẤT LỢI NHẤT
# ==============================================================================
def render_column_nm_png(info: ProjectInfo, col_rec: Dict[str, Any]) -> Optional[bytes]:
    from utils.perf_cache import cached_column_nm_png

    return cached_column_nm_png(info, col_rec, _render_column_nm_png_impl)


def _render_column_nm_png_impl(info: ProjectInfo, col_rec: Dict[str, Any]) -> Optional[bytes]:
    if not col_rec:
        return None
    bx = check_column_biaxial_tcvn5574(col_rec, info.materials.concrete_grade, info.materials.main_rebar_grade)
    W, H = 2200, 1080
    img = Image.new("RGB", (W, H), "#FFFFFF")
    draw = ImageDraw.Draw(img)
    f_title = _load_font(30, bold=True)
    f_lbl = _load_font(22, bold=True)
    f_sm = _load_font(19, bold=False)

    _draw_centered_text(
        draw,
        W / 2.0,
        48,
        f"BIỂU ĐỒ TƯƠNG TÁC N–M CỘT {bx['col_id']} ({bx['section']} mm, {bx['rebar_label']}) — D/C XIÊN = {bx['dc_bresler']:.3f}",
        f_title,
        "#0F172A",
    )

    n_min = min(min(bx["nx_curve"]), min(bx["ny_curve"]), -50.0) * 1.1
    n_max = max(bx["N_u0_kN"], bx["N_d_kN"]) * 1.08

    def _draw_panel(x0: float, x1: float, y0: float, y1: float, m_pts: List[float], n_pts: List[float], m_des: float, mu_val: float, p_title: str, line_c: str, fill_c: str) -> None:
        draw.rectangle([x0, y0, x1, y1], fill="#F8FAFC", outline="#94A3B8", width=2)
        _draw_centered_text(draw, 0.5 * (x0 + x1), y0 - 28, p_title, f_lbl, "#0F172A")
        m_max = max(max(m_pts), m_des, 10.0) * 1.15

        def to_px(m_v: float, n_v: float) -> Tuple[float, float]:
            px = x0 + (m_v / m_max) * (x1 - x0)
            py = y1 - ((n_v - n_min) / max(n_max - n_min, 1.0)) * (y1 - y0)
            return px, py

        # Lưới ngang & đường N=0, ν=0.65
        for n_tick in np.linspace(0.0, n_max, 5):
            _, py = to_px(0.0, float(n_tick))
            draw.line([(x0, py), (x1, py)], fill="#E2E8F0", width=2)
            draw.text((x0 - 95, py - 11), f"{int(n_tick)}", font=f_sm, fill="#334155")
        _, py0 = to_px(0.0, 0.0)
        draw.line([(x0, py0), (x1, py0)], fill="#64748B", width=3)
        _, py65 = to_px(0.0, bx["N_nu065_kN"])
        _draw_dashed_line(draw, (x0, py65), (x1, py65), "#D97706", width=3)
        draw.text((x1 - 240, py65 - 28), f"ν=0.65 ({bx['N_nu065_kN']:.0f} kN)", font=f_sm, fill="#B45309")

        poly = [to_px(0.0, n_pts[0])] + [to_px(m, n) for m, n in zip(m_pts, n_pts)] + [to_px(0.0, n_pts[-1])]
        draw.polygon(poly, fill=fill_c)
        draw.line([to_px(m, n) for m, n in zip(m_pts, n_pts)], fill=line_c, width=5)

        # Điểm nội lực thiết kế
        px_d, py_d = to_px(m_des, bx["N_d_kN"])
        pt_c = "#16A34A" if bx["ok"] else "#DC2626"
        draw.polygon([(px_d, py_d - 14), (px_d + 14, py_d), (px_d, py_d + 14), (px_d - 14, py_d)], fill=pt_c, outline="#0F172A", width=2)
        draw.text((min(px_d + 18, x1 - 240), max(py_d - 24, y0 + 10)), f"({m_des:.1f}, {bx['N_d_kN']:.0f})", font=f_lbl, fill=pt_c)
        _draw_centered_text(draw, 0.5 * (x0 + x1), y1 + 36, f"M_tt = {m_des:.1f} kNm | M_u(N) = {mu_val:.1f} kNm", f_sm, "#334155")

    _draw_panel(140, 1020, 150, 960, bx["mx_curve"], bx["nx_curve"], bx["Mx_design_kNm"], bx["Mux_N_kNm"], "Tương tác N – Mx (phương h)", "#1D4ED8", "#DBEAFE")
    _draw_panel(1200, 2080, 150, 960, bx["my_curve"], bx["ny_curve"], bx["My_design_kNm"], bx["Muy_N_kNm"], "Tương tác N – My (phương b)", "#15803D", "#DCFCE7")
    return _finish_png(img, 1100, 540)


# ==============================================================================
# CHUẨN HÓA ẢNH 2D NỀN TRẮNG IN ẤN CHO WORD / PDF & SƠ ĐỒ CẮT THÉP 11.7M PNG
# ==============================================================================
def ensure_white_print_png(png_bytes: Optional[bytes], add_border: bool = True) -> Optional[bytes]:
    """
    Chuẩn hóa ảnh PNG nhúng vào Thuyết minh Word / PDF sang nền trắng tinh (#FFFFFF) nét in ấn sắc nét:
    - Chuyển kênh alpha trong suốt sang nền trắng thuần.
    - Nếu phát hiện ảnh chụp nền tối (Dark Mode, trung bình sáng góc < 60), tự động đảo vùng nền tối sang trắng
      và đóng viền khung kỹ thuật mảnh để in giấy A4 đẹp & tiết kiệm mực.
    """
    if not png_bytes:
        return png_bytes
    try:
        raw_img = Image.open(io.BytesIO(png_bytes))
        if raw_img.mode in ("RGBA", "LA") or ("transparency" in raw_img.info):
            rgba = raw_img.convert("RGBA")
            white_bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            rgb = Image.alpha_composite(white_bg, rgba).convert("RGB")
        else:
            rgb = raw_img.convert("RGB")

        arr = np.asarray(rgb, dtype=np.uint8)
        h, w, _ = arr.shape
        # Kiểm tra độ sáng 4 góc để nhận diện ảnh Dark Mode
        corners = np.concatenate(
            [
                arr[: min(12, h), : min(12, w)].reshape(-1, 3),
                arr[: min(12, h), max(0, w - 12) :].reshape(-1, 3),
                arr[max(0, h - 12) :, : min(12, w)].reshape(-1, 3),
                arr[max(0, h - 12) :, max(0, w - 12) :].reshape(-1, 3),
            ],
            axis=0,
        )
        if float(corners.mean()) < 60.0:
            # Đảo độ sáng nền tối sang trắng cho bản in giấy
            inv = (255 - arr).astype(np.uint8)
            rgb = Image.fromarray(inv, mode="RGB")

        if add_border:
            draw = ImageDraw.Draw(rgb)
            draw.rectangle([0, 0, w - 1, h - 1], outline="#CBD5E1", width=2)

        buf = io.BytesIO()
        rgb.save(buf, format="PNG", optimize=True)
        return buf.getvalue()
    except Exception as exc:
        logger.warning("Không thể chuẩn hóa ảnh nền trắng in ấn (%s); giữ nguyên ảnh gốc.", exc)
        return png_bytes


def render_rebar_cutting_diagram_png(
    info: ProjectInfo,
    cut_res: Dict[str, Any],
    max_patterns: int = 14,
) -> Optional[bytes]:
    """Vẽ Sơ đồ cắt thép cây 11.7m nền trắng (#FFFFFF) độ phân giải cao 2x để in cho tổ sắt công trường & nhúng Word/PDF."""
    patterns = list((cut_res or {}).get("cutting_patterns") or [])[:max_patterns]
    if not patterns:
        return None
    stock_len_m = float((cut_res or {}).get("stock_len_m", 11.7) or 11.7)
    tots = (cut_res or {}).get("totals") or {}

    n_rows = len(patterns)
    W = 2200
    row_h = 84
    H = max(560, 260 + n_rows * row_h + 90)
    img = Image.new("RGB", (W, H), "#FFFFFF")
    draw = ImageDraw.Draw(img)

    f_title = _load_font(32, bold=True)
    f_sub = _load_font(22, bold=False)
    f_lbl = _load_font(20, bold=True)
    f_sm = _load_font(18, bold=False)

    _draw_centered_text(
        draw,
        W / 2.0,
        46,
        f"SƠ ĐỒ CẮT THÉP CÂY {stock_len_m:.1f}m — {info.project_name.upper()}",
        f_title,
        "#0F172A",
    )
    _draw_centered_text(
        draw,
        W / 2.0,
        88,
        f"Tổng KL thiết kế: {float(tots.get('design_kg', 0.0)):,.1f} kg  |  "
        f"KL đặt mua 11.7m: {float(tots.get('purchase_kg', 0.0)):,.1f} kg  |  "
        f"Hao hụt: {float(tots.get('overall_waste_pct', 0.0)):.2f}%  |  "
        f"Đề-xê tái dùng: {float(tots.get('reusable_kg', 0.0)):,.1f} kg",
        f_sub,
        "#334155",
    )

    # Chú giải màu chuẩn in ấn nền trắng
    leg_y = 132
    draw.rectangle([280, leg_y - 12, 315, leg_y + 12], fill="#DBEAFE", outline="#1D4ED8", width=2)
    draw.text((326, leg_y - 12), "Đoạn cắt hữu ích (kèm SH & L)", font=f_sm, fill="#0F172A")
    draw.rectangle([760, leg_y - 12, 795, leg_y + 12], fill="#FEF3C7", outline="#D97706", width=2)
    draw.text((806, leg_y - 12), "Đề-xê tái dùng (≥ 1.0m)", font=f_sm, fill="#0F172A")
    draw.rectangle([1180, leg_y - 12, 1215, leg_y + 12], fill="#F1F5F9", outline="#64748B", width=2)
    draw.text((1226, leg_y - 12), "Phế liệu vụn (< 1.0m)", font=f_sm, fill="#0F172A")

    x_bar0, x_bar1 = 360.0, 1790.0
    bar_w = x_bar1 - x_bar0
    seg_palette = ["#DBEAFE", "#DCFCE7", "#EDE9FE", "#E0F2FE", "#FCE7F3"]
    seg_outline = ["#1D4ED8", "#15803D", "#6D28D9", "#0369A1", "#BE185D"]

    y_cur = 185.0
    for idx, pat in enumerate(patterns):
        diam_s = str(pat.get("Đường kính", "Ø16"))
        code_s = str(pat.get("Tổ hợp cắt", f"P-{idx+1}"))
        qty_s = int(pat.get("Số cây 11.7m", 1) or 1)
        rem_m = float(pat.get("_rem_m", pat.get("Phần dư / cây (m)", 0.0)) or 0.0)
        cuts_raw = list(pat.get("_cuts_raw") or [])

        # Nhãn bên trái
        draw.text((34, y_cur + 12), f"{code_s[:18]}", font=f_lbl, fill="#0F172A")
        draw.text((34, y_cur + 38), f"{diam_s} × {qty_s} cây", font=f_sm, fill="#1D4ED8")

        # Khung ngoài cây 11.7m
        bh = 52.0
        draw.rectangle([x_bar0, y_cur + 8, x_bar1, y_cur + 8 + bh], fill="#FFFFFF", outline="#0F172A", width=3)

        cx = x_bar0
        for s_i, (mk, seg_m) in enumerate(cuts_raw):
            sw = max(8.0, min(x_bar1 - cx, (float(seg_m) / stock_len_m) * bar_w))
            fc = seg_palette[s_i % len(seg_palette)]
            oc = seg_outline[s_i % len(seg_outline)]
            draw.rectangle([cx, y_cur + 8, cx + sw, y_cur + 8 + bh], fill=fc, outline=oc, width=2)
            if sw >= 120.0:
                _draw_centered_text(draw, cx + sw / 2.0, y_cur + 8 + bh / 2.0, f"{mk} ({float(seg_m):.2f}m)", f_sm, "#0F172A")
            elif sw >= 55.0:
                _draw_centered_text(draw, cx + sw / 2.0, y_cur + 8 + bh / 2.0, f"{float(seg_m):.2f}", f_sm, "#0F172A")
            cx += sw

        if x_bar1 - cx > 4.0:
            is_reus = rem_m >= 1.0 - 1e-6
            r_fc = "#FEF3C7" if is_reus else "#F1F5F9"
            r_oc = "#D97706" if is_reus else "#64748B"
            draw.rectangle([cx, y_cur + 8, x_bar1, y_cur + 8 + bh], fill=r_fc, outline=r_oc, width=2)
            if x_bar1 - cx >= 70.0:
                _draw_centered_text(draw, 0.5 * (cx + x_bar1), y_cur + 8 + bh / 2.0, f"{rem_m:.2f}m", f_sm, "#92400E" if is_reus else "#475569")

        # Tóm tắt bên phải
        draw.text((x_bar1 + 18, y_cur + 12), f"Hữu ích: {stock_len_m - rem_m:.2f}m", font=f_sm, fill="#0F172A")
        draw.text((x_bar1 + 18, y_cur + 38), f"Dư: {rem_m:.2f}m ({'Tái dùng' if rem_m >= 1.0 else 'Vụn'})", font=f_sm, fill="#B45309" if rem_m >= 1.0 else "#64748B")
        y_cur += row_h

    # Thước chia mét ở chân sơ đồ
    y_axis = y_cur + 16
    draw.line([(x_bar0, y_axis), (x_bar1, y_axis)], fill="#334155", width=2)
    for m_tick in (0, 2, 4, 6, 8, 10, 11.7):
        tx = x_bar0 + (m_tick / stock_len_m) * bar_w
        draw.line([(tx, y_axis - 8), (tx, y_axis + 8)], fill="#334155", width=2)
        _draw_centered_text(draw, tx, y_axis + 24, f"{m_tick:g}m", f_sm, "#334155")

    out_h = max(320, int(H / 2))
    return ensure_white_print_png(_finish_png(img, 1100, out_h), add_border=True)
