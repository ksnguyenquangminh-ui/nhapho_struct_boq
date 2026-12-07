"""Bộ dựng Hình vẽ Kỹ thuật PNG (150 DPI bằng Pillow thuần) để nhúng trực tiếp vào Thuyết minh Word 12pt & PDF A4 Thép."""

from __future__ import annotations

import io
from typing import Any, Dict, List

from PIL import Image, ImageDraw

from exporters.steel_pdf_exporter import _load_font
from models.steel_townhouse_model import SteelTownhouseConfig
from models.steel_zamil_model import SteelZamilConfig

COL_NAVY = "#0F294A"
COL_TEXT = "#0F172A"
COL_MUTED = "#475569"
COL_GRID = "#E2E8F0"
COL_BORDER = "#CBD5E1"
COL_OK = "#10B981"
COL_WARN = "#F59E0B"
COL_FAIL = "#EF4444"
COL_2D = "#2563EB"
COL_3D = "#EA580C"


def _dc_col(dc: float) -> str:
    if dc > 1.0:
        return COL_FAIL
    if dc > 0.85:
        return COL_WARN
    return COL_OK


def _to_png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _render_2d_3d_compare_bar_png(detailed_rows: List[Dict[str, Any]], title: str) -> bytes:
    """Vẽ biểu đồ cột ghép ngang so sánh 2D vs Không gian 3D (kèm % chênh lệch) ra ảnh PNG chuẩn in ấn."""
    W, H = 1120, 480
    img = Image.new("RGB", (W, H), "white")
    drw = ImageDraw.Draw(img)

    f_ttl = _load_font("bold", 21)
    f_lbl = _load_font("reg", 16)
    f_val = _load_font("bold", 14)

    drw.rectangle((0, 0, W - 1, H - 1), outline=COL_BORDER, width=2)
    drw.text((24, 14), title, font=f_ttl, fill=COL_NAVY)

    # Chú giải màu
    drw.rectangle((W - 350, 18, W - 332, 34), fill=COL_2D)
    drw.text((W - 325, 16), "Khung phẳng 2D", font=f_lbl, fill=COL_TEXT)
    drw.rectangle((W - 180, 18, W - 162, 34), fill=COL_3D)
    drw.text((W - 155, 16), "Không gian 3D", font=f_lbl, fill=COL_TEXT)

    n = max(1, len(detailed_rows))
    top_y, bot_y = 58, H - 24
    left_x, right_x = 340, W - 130
    row_h = (bot_y - top_y) / n

    # Chuẩn hóa từng hàng theo giá trị lớn nhất của riêng hàng đó (vì đơn vị kN, kN·m, mm khác nhau)
    for idx, r in enumerate(detailed_rows):
        y0 = top_y + idx * row_h
        ym = y0 + row_h * 0.5
        if idx % 2 == 1:
            drw.rectangle((14, y0, W - 14, y0 + row_h), fill="#F8FAFC")
        drw.line((left_x, y0, left_x, y0 + row_h), fill=COL_BORDER, width=1)

        lbl = str(r["Chỉ tiêu so sánh"])[:38]
        drw.text((20, ym - 10), lbl, font=f_lbl, fill=COL_TEXT)

        v2 = max(0.0, float(r["2D"]))
        v3 = max(0.0, float(r["3D"]))
        vmax = max(v2, v3, 1e-6)
        bar_max_w = float(right_x - left_x - 20)
        bh = max(10, int(row_h * 0.27))

        w2 = max(4.0, (v2 / vmax) * bar_max_w)
        w3 = max(4.0, (v3 / vmax) * bar_max_w)
        drw.rectangle((left_x + 4, ym - bh - 2, left_x + 4 + w2, ym - 2), fill=COL_2D)
        drw.rectangle((left_x + 4, ym + 2, left_x + 4 + w3, ym + bh + 2), fill=COL_3D)

        drw.text((left_x + 10 + w2, ym - bh - 3), f"{v2:.1f}", font=f_val, fill=COL_2D)
        drw.text((left_x + 10 + w3, ym + 1), f"{v3:.1f}", font=f_val, fill=COL_3D)

        pct = float(r["Chênh lệch (%)"])
        p_col = COL_FAIL if abs(pct) > 15.0 else (COL_WARN if abs(pct) > 5.0 else COL_OK)
        drw.text((W - 105, ym - 9), f"{pct:+.1f}%", font=f_val, fill=p_col)

    return _to_png_bytes(img)


def render_zamil_2d_3d_compare_png(fem_3d: Dict[str, Any]) -> bytes:
    """Biểu đồ PNG so sánh Nội lực & Chuyển vị 2D vs Không gian 3D cho Khung Zamil."""
    return _render_2d_3d_compare_bar_png(
        fem_3d["detailed_compare_2d_3d"],
        "SO SÁNH NỘI LỰC & CHUYỂN VỊ: KHUNG PHẲNG 2D VS KHÔNG GIAN 3D (KHUNG ZAMIL)",
    )


def render_townhouse_2d_3d_compare_png(fem_3d: Dict[str, Any]) -> bytes:
    """Biểu đồ PNG so sánh Nội lực & Chuyển vị 2D vs Không gian 3D cho Nhà phố Khung thép."""
    return _render_2d_3d_compare_bar_png(
        fem_3d["detailed_compare_2d_3d"],
        "SO SÁNH NỘI LỰC & CHUYỂN VỊ: KHUNG 2D X–Y VS KHÔNG GIAN 3D (NHÀ PHỐ KHUNG THÉP)",
    )


def render_zamil_dc_and_envelope_png(cfg: SteelZamilConfig, fem_r: Dict[str, Any], des_r: Dict[str, Any]) -> bytes:
    """Vẽ sơ đồ Mặt đứng Khung Zamil tô màu D/C (trái) + Biểu đồ thanh D/C theo nhóm cấu kiện (phải)."""
    W, H = 1120, 480
    img = Image.new("RGB", (W, H), "white")
    drw = ImageDraw.Draw(img)

    f_ttl = _load_font("bold", 20)
    f_sub = _load_font("bold", 15)
    f_txt = _load_font("reg", 14)

    drw.rectangle((0, 0, W - 1, H - 1), outline=COL_BORDER, width=2)
    src_t = "Không gian 3D" if des_r.get("force_source") == "3D" else "Khung phẳng 2D"
    drw.text((22, 12), f"SƠ ĐỒ KIỂM TRA ỨNG SUẤT D/C KHUNG ZAMIL (TCVN 5575:2024 • NGUỒN: {src_t.upper()})", font=f_ttl, fill=COL_NAVY)

    geom = fem_r["mesh"]["geom"]
    g_dc = {g["group_code"]: float(g["dc_ratio"]) for g in des_r["group_summary"]}
    W_m = float(geom["total_width_m"])
    L_m = float(geom["span_m"])
    n_sp = int(geom["num_spans"])
    He = float(geom["eave_height_m"])
    Hr = float(geom["ridge_height_m"])
    hx = float(geom["haunch_x_m"])
    slope = (Hr - He) / (0.5 * L_m)

    # Khung trái: Mặt đứng Khung Zamil
    lx0, ly0, lx1, ly1 = 42, 62, 600, H - 56
    drw.rectangle((lx0 - 14, ly0 - 10, lx1 + 14, ly1 + 36), outline=COL_GRID, width=1)
    scale = min((lx1 - lx0 - 40) / max(W_m, 1.0), (ly1 - ly0 - 50) / max(Hr, 1.0))
    ox = lx0 + 0.5 * ((lx1 - lx0) - W_m * scale)
    oy = ly1 - 12

    def pt(xm: float, zm: float) -> tuple[float, float]:
        return (ox + xm * scale, oy - zm * scale)

    # Đường đất nền
    drw.line((lx0, oy, lx1, oy), fill=COL_MUTED, width=2)

    # Cột biên trái / phải / cột giữa
    c1l_dc = g_dc.get("C1_L", 0.5)
    c1r_dc = g_dc.get("C1_R", 0.5)
    drw.line([pt(0, 0), pt(0, He)], fill=_dc_col(c1l_dc), width=7)
    drw.line([pt(W_m, 0), pt(W_m, He)], fill=_dc_col(c1r_dc), width=7)
    drw.text((pt(0, He * 0.5)[0] + 6, pt(0, He * 0.5)[1] - 10), f"C1L\n{c1l_dc:.2f}", font=f_txt, fill=COL_TEXT)
    drw.text((pt(W_m, He * 0.5)[0] - 42, pt(W_m, He * 0.5)[1] - 10), f"C1R\n{c1r_dc:.2f}", font=f_txt, fill=COL_TEXT)

    if n_sp == 2:
        c2_dc = g_dc.get("C2", 0.5)
        drw.line([pt(L_m, 0), pt(L_m, He)], fill=_dc_col(c2_dc), width=6)
        drw.text((pt(L_m, He * 0.5)[0] + 6, pt(L_m, He * 0.5)[1] - 10), f"C2:{c2_dc:.2f}", font=f_txt, fill=COL_TEXT)

    # Kèo vát từng nhịp
    for sp in range(n_sp):
        x0 = sp * L_m
        xm = x0 + 0.5 * L_m
        x1 = x0 + L_m
        zh = He + hx * slope
        r1l, r2l = g_dc.get("R1_L", 0.5), g_dc.get("R2_L", 0.5)
        r2r, r1r = g_dc.get("R2_R", 0.5), g_dc.get("R1_R", 0.5)
        drw.line([pt(x0, He), pt(x0 + hx, zh)], fill=_dc_col(r1l), width=7)
        drw.line([pt(x0 + hx, zh), pt(xm, Hr)], fill=_dc_col(r2l), width=5)
        drw.line([pt(xm, Hr), pt(x1 - hx, zh)], fill=_dc_col(r2r), width=5)
        drw.line([pt(x1 - hx, zh), pt(x1, He)], fill=_dc_col(r1r), width=7)
        pm_r = pt(xm, Hr)
        drw.text((pm_r[0] - 32, pm_r[1] - 24), f"+{Hr:.2f}m", font=f_txt, fill=COL_NAVY)

    drw.text((lx0 + 6, ly1 + 8), f"W = {W_m:.1f} m • He = {He:.1f} m • Max D/C = {des_r['max_dc_ratio']:.3f} ({des_r['overall_status']})", font=f_sub, fill=COL_TEXT)

    # Khung phải: Biểu đồ thanh D/C từng nhóm + Xà gồ
    rx0, ry0, rx1, ry1 = 635, 62, W - 26, H - 46
    drw.text((rx0, ry0 - 6), "Tỷ số ứng suất D/C (Yêu cầu ≤ 1.00)", font=f_sub, fill=COL_NAVY)
    bars = [(g["group_code"], float(g["dc_ratio"])) for g in des_r["group_summary"]]
    bars.append(("Xà gồ", max(float(des_r["purlin"]["eta_strength"]), float(des_r["purlin"]["eta_deflection"]))))

    max_sc = max(1.15, max((v for _, v in bars), default=1.0) * 1.12)
    b_left = rx0 + 78
    b_w = float(rx1 - b_left - 54)
    x_lim = b_left + (1.0 / max_sc) * b_w
    drw.line((x_lim, ry0 + 22, x_lim, ry1), fill=COL_FAIL, width=2)
    drw.text((x_lim - 14, ry0 + 6), "1.0", font=f_txt, fill=COL_FAIL)

    step_y = (ry1 - (ry0 + 26)) / max(1, len(bars))
    for i, (code, val) in enumerate(bars):
        yc = ry0 + 26 + i * step_y + step_y * 0.5
        bw = max(4.0, (val / max_sc) * b_w)
        bh = max(12, int(step_y * 0.54))
        drw.text((rx0, yc - 8), code, font=f_sub, fill=COL_TEXT)
        drw.rectangle((b_left, yc - bh * 0.5, b_left + bw, yc + bh * 0.5), fill=_dc_col(val))
        drw.text((b_left + bw + 6, yc - 8), f"{val:.3f}", font=f_txt, fill=COL_TEXT)

    return _to_png_bytes(img)


def render_townhouse_frame_dc_png(cfg: SteelTownhouseConfig, fem_r: Dict[str, Any], des_r: Dict[str, Any]) -> bytes:
    """Vẽ Mặt đứng Khung thép Nhà phố tô màu D/C (trái) + Đường cong Chuyển vị tầng X–Y vs [H/300] (phải)."""
    W, H = 1120, 480
    img = Image.new("RGB", (W, H), "white")
    drw = ImageDraw.Draw(img)

    f_ttl = _load_font("bold", 20)
    f_sub = _load_font("bold", 15)
    f_txt = _load_font("reg", 14)

    drw.rectangle((0, 0, W - 1, H - 1), outline=COL_BORDER, width=2)
    src_t = "Không gian 3D" if des_r.get("force_source") == "3D" else "Khung phẳng 2D"
    drw.text((22, 12), f"SƠ ĐỒ D/C & CHUYỂN VỊ TẦNG NHÀ PHỐ KHUNG THÉP (TCVN 5575:2024 • {src_t.upper()})", font=f_ttl, fill=COL_NAVY)

    geom = fem_r["geom"]
    xs = geom["x_coords_m"]
    stories = geom["stories"]
    W_m = float(geom["width_x_m"])
    H_m = float(geom["total_height_m"])
    col_dc = {int(c["story_index"]): float(c["dc_ratio"]) for c in des_r["column_checks"]}
    mb_dc = float(des_r["beam_checks"][0]["max_dc"]) if des_r["beam_checks"] else 0.5

    # Trái: Mặt đứng khung X tô màu D/C
    lx0, ly0, lx1, ly1 = 56, 62, 520, H - 56
    drw.rectangle((lx0 - 20, ly0 - 10, lx1 + 20, ly1 + 36), outline=COL_GRID, width=1)
    sc = min((lx1 - lx0 - 80) / max(W_m, 1.0), (ly1 - ly0 - 30) / max(H_m, 1.0))
    ox = lx0 + 0.5 * ((lx1 - lx0) - W_m * sc)
    oy = ly1 - 10

    def pt(xm: float, zm: float) -> tuple[float, float]:
        return (ox + xm * sc, oy - zm * sc)

    drw.line((lx0, oy, lx1, oy), fill=COL_MUTED, width=2)
    for st_o in stories:
        si = st_o["index"]
        zb, zt = float(st_o["z_bot_m"]), float(st_o["z_top_m"])
        cdc = col_dc.get(si, 0.5)
        for xm in xs:
            drw.line([pt(xm, zb), pt(xm, zt)], fill=_dc_col(cdc), width=6)
        drw.line([pt(0.0, zt), pt(W_m, zt)], fill=_dc_col(mb_dc), width=5)
        pr = pt(W_m, 0.5 * (zb + zt))
        drw.text((pr[0] + 10, pr[1] - 8), f"T{si}: D/C={cdc:.2f}", font=f_txt, fill=COL_TEXT)

    drw.text((lx0 - 6, ly1 + 8), f"{geom['num_stories']} tầng (H={H_m:.1f}m) • Deck D/C={des_r['deck']['max_dc']:.2f} • Max D/C={des_r['max_dc_ratio']:.3f}", font=f_sub, fill=COL_TEXT)

    # Phải: Biểu đồ đường cong Chuyển vị tầng phương X & Y vs giới hạn [H/300]
    rx0, ry0, rx1, ry1 = 600, 62, W - 36, H - 56
    srv = fem_r["serviceability"]
    sx_list = srv["story_drifts_x"]
    sy_list = srv["story_drifts_y"]
    lim = float(srv["top_limit_mm"])
    max_d = max(lim * 1.15, float(srv["top_drift_x_mm"]) * 1.15, float(srv["top_drift_y_mm"]) * 1.15, 5.0)

    drw.text((rx0, ry0 - 6), f"Chuyển vị ngang các tầng (mm) vs [H/300]={lim:.1f} mm", font=f_sub, fill=COL_NAVY)
    px0, py0, px1, py1 = rx0 + 48, ry0 + 26, rx1 - 10, ry1
    drw.rectangle((px0, py0, px1, py1), outline=COL_BORDER, width=1)

    def dpt(d_mm: float, lvl: int) -> tuple[float, float]:
        n_l = max(1, len(sx_list))
        x = px0 + (d_mm / max_d) * (px1 - px0)
        y = py1 - (lvl / n_l) * (py1 - py0)
        return (x, y)

    # Đường giới hạn đỏ [H/300]
    x_l = dpt(lim, 0)[0]
    drw.line((x_l, py0, x_l, py1), fill=COL_FAIL, width=2)
    drw.text((x_l - 38, py0 + 4), "[H/300]", font=f_txt, fill=COL_FAIL)

    pts_x = [dpt(0.0, 0)] + [dpt(float(r["disp_mm"]), i + 1) for i, r in enumerate(sx_list)]
    pts_y = [dpt(0.0, 0)] + [dpt(float(r["disp_mm"]), i + 1) for i, r in enumerate(sy_list)]
    drw.line(pts_x, fill=COL_2D, width=4)
    drw.line(pts_y, fill=COL_3D, width=4)
    for i, r in enumerate(sx_list, 1):
        py_i = dpt(0.0, i)[1]
        drw.text((rx0, py_i - 8), f"T{i}", font=f_txt, fill=COL_TEXT)
    drw.text((px0 + 8, py1 + 10), f"Xanh: Phương X ({srv['top_drift_x_mm']:.1f} mm)  |  Cam: Phương Y ({srv['top_drift_y_mm']:.1f} mm)", font=f_txt, fill=COL_TEXT)

    return _to_png_bytes(img)


def render_zamil_moment_diagram_png(fem_r: Dict[str, Any], combo_code: str | None = None) -> bytes:
    """Vẽ ảnh PNG 150 DPI Biểu đồ Mô-men uốn M (kN·m) Khung Zamil CÓ IN TRỊ SỐ TRỰC TIẾP để nhúng Word & PDF."""
    import math as _m

    W_px, H_px = 1120, 480
    img = Image.new("RGB", (W_px, H_px), "white")
    drw = ImageDraw.Draw(img)
    f_ttl = _load_font("bold", 20)
    f_val = _load_font("bold", 14)
    f_sub = _load_font("reg", 14)

    mesh = fem_r["mesh"]
    segments = mesh["segments"]
    geom = mesh["geom"]
    W_m = float(geom["total_width_m"])
    Hr = float(geom["ridge_height_m"])

    # Chọn tổ hợp ULS có |M| lớn nhất nếu không chỉ định
    if combo_code and combo_code in fem_r["combo_results"]:
        c_code = combo_code
    else:
        uls_items = [r for r in fem_r["combo_results"].values() if r.state == "ULS"]
        best_r = max(uls_items, key=lambda r: max((sf.M_max_abs_kNm for sf in r.segment_forces.values()), default=0.0))
        c_code = best_r.combo_code
    cr = fem_r["combo_results"][c_code]

    all_m = [max(abs(sf.M_i_kNm), abs(sf.M_j_kNm), abs(sf.M_mid_kNm)) for sf in cr.segment_forces.values()]
    max_m = max(all_m) if all_m else 1.0
    m_scale = (0.14 * W_m) / max(max_m, 1e-6)

    drw.rectangle((0, 0, W_px - 1, H_px - 1), outline=COL_BORDER, width=2)
    drw.text((22, 12), f"BIỂU ĐỒ MÔ-MEN UỐN M (kN·m) KHUNG ZAMIL — {c_code} (MAX = {max_m:.1f} kN·m)", font=f_ttl, fill=COL_NAVY)

    pad_x, pad_top, pad_bot = 120, 74, 62
    sc = min((W_px - 2 * pad_x) / max(W_m + 0.35 * W_m, 1.0), (H_px - pad_top - pad_bot) / max(Hr + 0.25 * W_m, 1.0))
    ox = W_px * 0.5 - (W_m * 0.5) * sc
    oy = H_px - pad_bot

    def pt(xm: float, zm: float) -> tuple[float, float]:
        return (ox + xm * sc, oy - zm * sc)

    drw.line((40, oy, W_px - 40, oy), fill=COL_GRID, width=2)

    by_grp: Dict[str, list] = {}
    for seg in segments:
        sf = cr.segment_forces[seg.seg_id]
        dx, dy = seg.x_j - seg.x_i, seg.y_j - seg.y_i
        L = max(_m.hypot(dx, dy), 1e-6)
        nx, ny = -dy / L, dx / L
        v0, vm, v1 = sf.M_i_kNm, sf.M_mid_kNm, sf.M_j_kNm
        xm, ym = 0.5 * (seg.x_i + seg.x_j), 0.5 * (seg.y_i + seg.y_j)
        poly = [
            pt(seg.x_i, seg.y_i),
            pt(seg.x_i - nx * v0 * m_scale, seg.y_i - ny * v0 * m_scale),
            pt(xm - nx * vm * m_scale, ym - ny * vm * m_scale),
            pt(seg.x_j - nx * v1 * m_scale, seg.y_j - ny * v1 * m_scale),
            pt(seg.x_j, seg.y_j),
        ]
        drw.polygon(poly, fill="#FEE2E2", outline="#DC2626")
        drw.line([pt(seg.x_i, seg.y_i), pt(seg.x_j, seg.y_j)], fill=COL_NAVY, width=3)
        by_grp.setdefault(seg.group_code, []).append((seg, nx, ny, v0, vm, v1))

    # Gắn trị số M tại các điểm đặc trưng chống chồng chữ
    cands = []
    pad_n = 0.032 * W_m
    for g_items in by_grp.values():
        s0, nx0, ny0, v0, _, _ = g_items[0]
        s1, nx1, ny1, _, _, v1 = g_items[-1]
        best_p = max(g_items, key=lambda it: max(it[3], it[4], it[5]))
        best_n = min(g_items, key=lambda it: min(it[3], it[4], it[5]))
        for prio, bx, by, nx_v, ny_v, val in [
            (2, s0.x_i, s0.y_i, nx0, ny0, v0),
            (2, s1.x_j, s1.y_j, nx1, ny1, v1),
            (3, 0.5 * (best_p[0].x_i + best_p[0].x_j), 0.5 * (best_p[0].y_i + best_p[0].y_j), best_p[1], best_p[2], best_p[4]),
            (3, 0.5 * (best_n[0].x_i + best_n[0].x_j), 0.5 * (best_n[0].y_i + best_n[0].y_j), best_n[1], best_n[2], best_n[4]),
        ]:
            if abs(val) < 0.06 * max_m:
                continue
            sgn = -1.0 if val >= 0.0 else 1.0
            px_l, py_l = pt(bx - nx_v * val * m_scale + sgn * nx_v * pad_n, by - ny_v * val * m_scale + sgn * ny_v * pad_n)
            cands.append((prio, abs(val), px_l, py_l, val))

    cands.sort(key=lambda t: (t[0], t[1]), reverse=True)
    placed = []
    for _, _, lx, ly, val in cands:
        if any(_m.hypot(lx - x0, ly - y0) < 62.0 for x0, y0 in placed):
            continue
        placed.append((lx, ly))
        drw.text((lx - 20, ly - 8), f"{val:+.1f}", font=f_val, fill="#B91C1C")
        if len(placed) >= 14:
            break

    drw.text((22, H_px - 30), f"Quy ước: Vẽ về thớ căng (M < 0 căng trên/ngoài • M > 0 căng dưới/trong) • Đơn vị: kN·m", font=f_sub, fill=COL_MUTED)
    return _to_png_bytes(img)


def render_townhouse_moment_diagram_png(fem_r: Dict[str, Any], combo_code: str | None = None) -> bytes:
    """Vẽ ảnh PNG 150 DPI Biểu đồ Mô-men uốn M (kN·m) Khung X Nhà phố Thép CÓ IN TRỊ SỐ TRỰC TIẾP cho Word & PDF."""
    import math as _m

    W_px, H_px = 1120, 480
    img = Image.new("RGB", (W_px, H_px), "white")
    drw = ImageDraw.Draw(img)
    f_ttl = _load_font("bold", 20)
    f_val = _load_font("bold", 13)
    f_sub = _load_font("reg", 14)

    sol_x = fem_r["frame_X"]
    mesh = sol_x["mesh"]
    members = mesh["members"]
    nodes = mesh["nodes"]
    W_m = max((n.x_m for n in nodes), default=5.0)
    H_m = max((n.y_m for n in nodes), default=12.0)

    if combo_code and combo_code in sol_x["combo_solutions"]:
        c_code = combo_code
    else:
        uls_items = [r for r in sol_x["combo_solutions"].values() if r.state == "ULS"]
        best_r = max(uls_items, key=lambda r: max((mf.M_max_abs_kNm for mf in r.member_forces.values()), default=0.0))
        c_code = best_r.combo_code
    cr = sol_x["combo_solutions"][c_code]

    all_m = [max(abs(mf.M_i_kNm), abs(mf.M_j_kNm), abs(mf.M_mid_kNm)) for mf in cr.member_forces.values()]
    max_m = max(all_m) if all_m else 1.0
    m_scale = max(0.55, 0.14 * W_m) / max(max_m, 1e-6)

    drw.rectangle((0, 0, W_px - 1, H_px - 1), outline=COL_BORDER, width=2)
    drw.text((22, 12), f"BIỂU ĐỒ MÔ-MEN UỐN M (kN·m) KHUNG X NHÀ PHỐ THÉP — {c_code} (MAX = {max_m:.1f} kN·m)", font=f_ttl, fill=COL_NAVY)

    pad_top, pad_bot = 68, 52
    sc = min((W_px - 260) / max(W_m + 0.5 * W_m, 1.0), (H_px - pad_top - pad_bot) / max(H_m + 1.2, 1.0))
    ox = W_px * 0.5 - (W_m * 0.5) * sc
    oy = H_px - pad_bot

    def pt(xm: float, zm: float) -> tuple[float, float]:
        return (ox + xm * sc, oy - zm * sc)

    drw.line((80, oy, W_px - 80, oy), fill=COL_GRID, width=2)

    cands = []
    pad_n = max(0.22, 0.035 * max(W_m, H_m * 0.4))
    for m in members:
        mf = cr.member_forces[m.mem_id]
        dx, dy = m.x_j - m.x_i, m.y_j - m.y_i
        L = max(_m.hypot(dx, dy), 1e-6)
        ux, uy = dx / L, dy / L
        nx, ny = -dy / L, dx / L
        v0, vm, v1 = mf.M_i_kNm, mf.M_mid_kNm, mf.M_j_kNm
        xm, ym = 0.5 * (m.x_i + m.x_j), 0.5 * (m.y_i + m.y_j)
        poly = [
            pt(m.x_i, m.y_i),
            pt(m.x_i - nx * v0 * m_scale, m.y_i - ny * v0 * m_scale),
            pt(xm - nx * vm * m_scale, ym - ny * vm * m_scale),
            pt(m.x_j - nx * v1 * m_scale, m.y_j - ny * v1 * m_scale),
            pt(m.x_j, m.y_j),
        ]
        drw.polygon(poly, fill="#FEE2E2", outline="#DC2626")
        drw.line([pt(m.x_i, m.y_i), pt(m.x_j, m.y_j)], fill=COL_NAVY, width=3)

        sh = 0.14 * L
        for prio, bx, by, val in [
            (2, m.x_i + ux * sh, m.y_i + uy * sh, v0),
            (3 if m.role == "beam" else 1, xm, ym, vm),
            (2, m.x_j - ux * sh, m.y_j - uy * sh, v1),
        ]:
            if abs(val) < 0.07 * max_m:
                continue
            sgn = -1.0 if val >= 0.0 else 1.0
            lx, ly = pt(bx - nx * val * m_scale + sgn * nx * pad_n, by - ny * val * m_scale + sgn * ny * pad_n)
            cands.append((prio, abs(val), lx, ly, val))

    cands.sort(key=lambda t: (t[0], t[1]), reverse=True)
    placed = []
    for _, _, lx, ly, val in cands:
        if any(_m.hypot(lx - x0, ly - y0) < 46.0 for x0, y0 in placed):
            continue
        placed.append((lx, ly))
        drw.text((lx - 18, ly - 7), f"{val:+.1f}", font=f_val, fill="#B91C1C")
        if len(placed) >= 20:
            break

    drw.text((22, H_px - 28), f"Quy ước: Biểu đồ Mô-men vẽ về thớ căng (kN·m) — Trị số hiển thị tại gối, giữa nhịp dầm & đầu cột", font=f_sub, fill=COL_MUTED)
    return _to_png_bytes(img)
