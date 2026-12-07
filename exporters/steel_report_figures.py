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
