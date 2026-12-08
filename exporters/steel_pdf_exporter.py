"""Bộ xuất Thuyết minh Tính toán Kết cấu Nhà Thép ra PDF (.pdf) chuẩn A4 150 DPI bằng Pillow (0 gói phụ thuộc ngoài)."""

from __future__ import annotations

import io
import logging
import os
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont

from core.steel.steel_space_frame_3d import (
    run_steel_townhouse_space_frame_3d,
    run_zamil_space_frame_3d,
)
from core.steel.townhouse_connections_boq import build_steel_townhouse_connections_and_boq
from core.steel.townhouse_design import run_steel_townhouse_design
from core.steel.townhouse_fem import run_steel_townhouse_fem
from core.steel.zamil_connections_boq import build_zamil_connections_and_boq
from core.steel.zamil_design import run_zamil_design_checks
from core.steel.zamil_fem import run_zamil_fem_analysis
from models.project_model import ProjectInfo, resolve_effective_building_grade
from models.steel_townhouse_model import SteelTownhouseConfig
from models.steel_zamil_model import SteelZamilConfig
from utils.steel_calc_notes import (
    build_steel_townhouse_connections_memo,
    build_steel_townhouse_design_memo,
    build_steel_townhouse_fem_memo,
    build_steel_townhouse_load_memo,
    build_zamil_connections_memo,
    build_zamil_design_memo,
    build_zamil_fem_memo,
    build_zamil_load_memo,
    steel_memo_to_word_lines,
)

logger = logging.getLogger(__name__)

# Khổ A4 @ 150 DPI (210 x 297 mm) — đồng bộ chuẩn exporters/pdf_report_exporter.py
A4_W = 1240
A4_H = 1754
MARGIN_X = 72
MARGIN_TOP = 84
MARGIN_BOTTOM = 84
USABLE_W = A4_W - 2 * MARGIN_X

COL_NAVY = "#0F294A"
COL_BLUE = "#1E3A5F"
COL_BORDER = "#CBD5E1"
COL_ROW_ALT = "#F8FAFC"
COL_TEXT = "#0F172A"
COL_MUTED = "#475569"

_FONT_PATH_CACHE: Optional[Tuple[Optional[str], Optional[str], Optional[str]]] = None


def _resolve_vn_font_paths() -> Tuple[Optional[str], Optional[str], Optional[str]]:
    global _FONT_PATH_CACHE
    if _FONT_PATH_CACHE is not None:
        return _FONT_PATH_CACHE

    win_fonts = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    search_dirs = [win_fonts, "/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/truetype/liberation"]
    candidates = [
        ("times.ttf", "timesbd.ttf", "timesi.ttf"),
        ("tahoma.ttf", "tahomabd.ttf", "tahoma.ttf"),
        ("arial.ttf", "arialbd.ttf", "ariali.ttf"),
        ("DejaVuSerif.ttf", "DejaVuSerif-Bold.ttf", "DejaVuSerif-Italic.ttf"),
    ]
    for f_reg, f_bold, f_ital in candidates:
        for d in search_dirs:
            p_reg = os.path.join(d, f_reg)
            if os.path.isfile(p_reg):
                p_bold = os.path.join(d, f_bold) if os.path.isfile(os.path.join(d, f_bold)) else p_reg
                p_ital = os.path.join(d, f_ital) if os.path.isfile(os.path.join(d, f_ital)) else p_reg
                _FONT_PATH_CACHE = (p_reg, p_bold, p_ital)
                return _FONT_PATH_CACHE
    _FONT_PATH_CACHE = (None, None, None)
    return _FONT_PATH_CACHE


def _load_font(style: str = "reg", size_px: int = 23) -> ImageFont.ImageFont:
    p_reg, p_bold, p_ital = _resolve_vn_font_paths()
    path = p_bold if style == "bold" else (p_ital if style == "ital" else p_reg)
    if path:
        try:
            return ImageFont.truetype(path, size_px)
        except Exception as exc:
            logger.debug("Không tải được font %s (%dpx): %s", path, size_px, exc)
    return ImageFont.load_default()


class _A4PdfCanvasBuilder:
    """Bộ dàn trang PDF khổ A4 đa trang bằng Pillow (hỗ trợ tiêu đề, đoạn văn tự ngắt dòng, bảng lặp header & ký duyệt)."""

    def __init__(self, running_title: str, project_name: str) -> None:
        self.running_title = running_title
        self.project_short = str(project_name or "Công trình Kết cấu Thép")[:64]
        self.stamp = datetime.now().strftime("%d/%m/%Y")
        self.pages: List[Image.Image] = []
        self.draws: List[ImageDraw.ImageDraw] = []
        self.y = MARGIN_TOP

        self.f_org = _load_font("bold", 22)
        self.f_title = _load_font("bold", 28)
        self.f_sub = _load_font("ital", 21)
        self.f_h1 = _load_font("bold", 24)
        self.f_h2 = _load_font("bold", 21)
        self.f_body = _load_font("reg", 21)
        self.f_th = _load_font("bold", 18)
        self.f_td = _load_font("reg", 18)
        self.f_hdr = _load_font("reg", 16)
        self._new_page()

    def _new_page(self) -> None:
        img = Image.new("RGB", (A4_W, A4_H), "white")
        drw = ImageDraw.Draw(img)
        self.pages.append(img)
        self.draws.append(drw)
        self.y = MARGIN_TOP

    @property
    def draw(self) -> ImageDraw.ImageDraw:
        return self.draws[-1]

    def _text_w(self, text: str, font: ImageFont.ImageFont) -> float:
        bbox = self.draw.textbbox((0, 0), text, font=font)
        return float(bbox[2] - bbox[0])

    def _wrap_text(self, text: str, font: ImageFont.ImageFont, max_w: float) -> List[str]:
        s = str(text or "").strip()
        if not s:
            return [""]
        words = s.split()
        lines: List[str] = []
        cur = ""
        for w in words:
            cand = f"{cur} {w}".strip()
            if self._text_w(cand, font) <= max_w:
                cur = cand
            else:
                if cur:
                    lines.append(cur)
                # Nếu 1 từ quá dài vượt max_w, cắt theo ký tự để không tràn ô bảng
                if self._text_w(w, font) > max_w:
                    chunk = ""
                    for ch in w:
                        if self._text_w(chunk + ch, font) <= max_w:
                            chunk += ch
                        else:
                            if chunk:
                                lines.append(chunk)
                            chunk = ch
                    cur = chunk
                else:
                    cur = w
        if cur:
            lines.append(cur)
        return lines or [""]

    def _ensure_space(self, needed_h: float) -> None:
        if self.y + needed_h > (A4_H - MARGIN_BOTTOM):
            self._new_page()

    def add_spacer(self, px: int = 12) -> None:
        self.y += px

    def add_centered(self, text: str, font: ImageFont.ImageFont, color: str = COL_TEXT, line_h: int = 32, gap_after: int = 6) -> None:
        for ln in self._wrap_text(text, font, USABLE_W):
            self._ensure_space(line_h)
            w = self._text_w(ln, font)
            self.draw.text(((A4_W - w) * 0.5, self.y), ln, font=font, fill=color)
            self.y += line_h
        self.y += gap_after

    def add_chapter(self, title: str) -> None:
        self._ensure_space(80)
        self.y += 10
        self.draw.rectangle((MARGIN_X, self.y, MARGIN_X + USABLE_W, self.y + 36), fill="#EFF6FF")
        self.draw.rectangle((MARGIN_X, self.y, MARGIN_X + 6, self.y + 36), fill=COL_NAVY)
        self.draw.text((MARGIN_X + 16, self.y + 5), title, font=self.f_h1, fill=COL_NAVY)
        self.y += 46

    def add_subheading(self, text: str) -> None:
        self._ensure_space(48)
        self.y += 4
        for ln in self._wrap_text(text, self.f_h2, USABLE_W):
            self._ensure_space(28)
            self.draw.text((MARGIN_X, self.y), ln, font=self.f_h2, fill=COL_TEXT)
            self.y += 28
        self.y += 2

    def add_paragraph(self, text: str, indent: int = 0, color: str = COL_TEXT) -> None:
        for ln in self._wrap_text(text, self.f_body, USABLE_W - indent):
            self._ensure_space(28)
            self.draw.text((MARGIN_X + indent, self.y), ln, font=self.f_body, fill=color)
            self.y += 27
        self.y += 4

    def add_memo(self, memo_md: str) -> None:
        for ln in steel_memo_to_word_lines(memo_md):
            if ln.startswith(("1.", "2.", "3.", "4.", "Thuyết minh")):
                self.add_subheading(ln)
            elif ln.startswith("- "):
                self.add_paragraph(f"• {ln[2:].strip()}", indent=16)
            else:
                self.add_paragraph(ln)

    def add_table(self, headers: Sequence[str], rows: Sequence[Sequence[Any]], col_weights: Sequence[float]) -> None:
        tot_w = sum(col_weights) or 1.0
        col_ws = [USABLE_W * (w / tot_w) for w in col_weights]
        pad_x, pad_y = 8, 6
        line_h = 22

        def _measure_row(cells: Sequence[Any], font: ImageFont.ImageFont) -> Tuple[List[List[str]], float]:
            wrapped = [self._wrap_text(str(c), font, max(28.0, cw - 2 * pad_x)) for c, cw in zip(cells, col_ws)]
            max_lines = max((len(wl) for wl in wrapped), default=1)
            return wrapped, max_lines * line_h + 2 * pad_y

        def _draw_row(wrapped: List[List[str]], row_h: float, font: ImageFont.ImageFont, fill_bg: str, text_col: str, center_all: bool) -> None:
            x = float(MARGIN_X)
            for idx, (wl, cw) in enumerate(zip(wrapped, col_ws)):
                self.draw.rectangle((x, self.y, x + cw, self.y + row_h), fill=fill_bg, outline=COL_BORDER, width=1)
                block_h = len(wl) * line_h
                ty = self.y + max(pad_y, (row_h - block_h) * 0.5)
                for ln in wl:
                    if center_all or idx > 0:
                        lw = self._text_w(ln, font)
                        tx = x + max(pad_x, (cw - lw) * 0.5)
                    else:
                        tx = x + pad_x
                    self.draw.text((tx, ty), ln, font=font, fill=text_col)
                    ty += line_h
                x += cw
            self.y += row_h

        hdr_wrapped, hdr_h = _measure_row(headers, self.f_th)
        first_row_h = _measure_row(rows[0], self.f_td)[1] if rows else 0.0
        self._ensure_space(hdr_h + first_row_h + 6)
        _draw_row(hdr_wrapped, hdr_h, self.f_th, COL_BLUE, "#FFFFFF", center_all=True)

        for r_idx, row in enumerate(rows):
            r_wrapped, r_h = _measure_row(row, self.f_td)
            if self.y + r_h > (A4_H - MARGIN_BOTTOM):
                self._new_page()
                _draw_row(hdr_wrapped, hdr_h, self.f_th, COL_BLUE, "#FFFFFF", center_all=True)
            bg = COL_ROW_ALT if r_idx % 2 == 1 else "#FFFFFF"
            _draw_row(r_wrapped, r_h, self.f_td, bg, COL_TEXT, center_all=False)
        self.y += 10

    def add_png_image(self, png_bytes: bytes, caption: str = "", max_h: int = 460) -> None:
        im = Image.open(io.BytesIO(png_bytes)).convert("RGB")
        scale = min(USABLE_W / max(im.width, 1), max_h / max(im.height, 1))
        nw = max(100, int(round(im.width * scale)))
        nh = max(80, int(round(im.height * scale)))
        im_r = im.resize((nw, nh), Image.Resampling.LANCZOS)
        self._ensure_space(nh + (38 if caption else 14))
        px = int(MARGIN_X + (USABLE_W - nw) * 0.5)
        py = int(self.y)
        self.pages[-1].paste(im_r, (px, py))
        self.y += nh + 6
        if caption:
            self.add_centered(caption, self.f_sub, COL_MUTED, line_h=24, gap_after=8)

    def add_signature(self, info: ProjectInfo) -> None:
        self._ensure_space(165)
        self.y += 18
        org_name = str(getattr(info, "design_unit", "") or "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA").upper()
        for txt, font, col, dy in [
            (org_name, self.f_h2, COL_TEXT, 28),
            ("Người lập thuyết minh & Chủ trì thiết kế", self.f_sub, COL_MUTED, 76),
            ("Giám Đốc. Kỹ Sư Nguyễn Quang Minh", self.f_h2, COL_NAVY, 28),
        ]:
            w = self._text_w(txt, font)
            self.draw.text((A4_W - MARGIN_X - w, self.y), txt, font=font, fill=col)
            self.y += dy

    def build_bytes(self) -> bytes:
        total_pages = len(self.pages)
        for p_idx, drw in enumerate(self.draws, 1):
            # Header & Footer chuẩn trên mọi trang
            drw.text((MARGIN_X, 34), f"{self.running_title} — {self.project_short}", font=self.f_hdr, fill=COL_MUTED)
            drw.line((MARGIN_X, 58, A4_W - MARGIN_X, 58), fill=COL_BORDER, width=1)
            drw.line((MARGIN_X, A4_H - 62, A4_W - MARGIN_X, A4_H - 62), fill=COL_BORDER, width=1)
            drw.text((MARGIN_X, A4_H - 48), f"Ngày xuất: {self.stamp} • TCVN 5575:2024 & TCVN 2737:2023", font=self.f_hdr, fill=COL_MUTED)
            pg_txt = f"Trang {p_idx}/{total_pages}"
            pg_w = float(drw.textbbox((0, 0), pg_txt, font=self.f_hdr)[2])
            drw.text((A4_W - MARGIN_X - pg_w, A4_H - 48), pg_txt, font=self.f_hdr, fill=COL_MUTED)

        buf = io.BytesIO()
        self.pages[0].save(
            buf,
            format="PDF",
            resolution=150.0,
            save_all=True,
            append_images=self.pages[1:],
        )
        return buf.getvalue()


# ==============================================================================
# 1. XUẤT THUYẾT MINH PDF KHUNG ZAMIL (.pdf)
# ==============================================================================
def export_zamil_pdf_bytes(
    info: ProjectInfo,
    fem: Optional[Dict[str, Any]] = None,
    fem_3d: Optional[Dict[str, Any]] = None,
    design: Optional[Dict[str, Any]] = None,
    conn_boq: Optional[Dict[str, Any]] = None,
) -> bytes:
    """Xuất Thuyết minh Tính toán Kết cấu Khung Zamil đầy đủ 5 chương sang PDF (.pdf) chuẩn A4."""
    cfg: SteelZamilConfig = info.steel_zamil
    fem_r = fem or run_zamil_fem_analysis(info, cfg)
    f3d = fem_3d or run_zamil_space_frame_3d(info, cfg, fem_2d=fem_r)
    des_r = design or run_zamil_design_checks(info, fem_result=fem_r, cfg=cfg, fem_3d=f3d)
    cb = conn_boq or build_zamil_connections_and_boq(info, fem_result=fem_r, design_result=des_r)

    geom = fem_r["mesh"]["geom"]
    loads = fem_r["loads"]
    kpi = cb["kpi"]
    src_lbl = "Khung Không gian 3D (6 DOF/nút)" if des_r.get("force_source") == "3D" else "Khung phẳng 2D"
    org_name = str(getattr(info, "design_unit", "") or "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA").upper()

    pdf = _A4PdfCanvasBuilder("Thuyết minh Khung Zamil", info.project_name)
    pdf.add_centered(org_name, pdf.f_org, COL_TEXT, line_h=28, gap_after=4)
    pdf.add_centered("THUYẾT MINH TÍNH TOÁN KẾT CẤU KHUNG THÉP TIỀN CHẾ (ZAMIL)", pdf.f_title, COL_NAVY, line_h=34, gap_after=4)
    pdf.add_centered(f"Công trình: {info.project_name} — Địa điểm: {info.address or info.location}", pdf.f_sub, COL_MUTED, line_h=26, gap_after=10)

    # CHƯƠNG 1
    pdf.add_chapter("CHƯƠNG 1. CƠ SỞ THIẾT KẾ, HÌNH HỌC & VẬT LIỆU THÉP")
    pdf.add_paragraph(
        f"Tiêu chuẩn áp dụng: TCVN 5575:2024 (Kết cấu thép), TCVN 2737:2023 (Tải trọng và tác động), TCVN 6084:2012 (Bản vẽ kết cấu). "
        f"Cấp công trình: {resolve_effective_building_grade(info)}. Nguồn nội lực thiết kế áp dụng: {src_lbl}. "
        f"Mác thép khung chính: {cfg.steel_grade} (f = {des_r['material']['f_MPa']:.0f} MPa, fv = {des_r['material']['fv_MPa']:.0f} MPa, E = {des_r['material']['E_MPa']:,.0f} MPa)."
    )
    pdf.add_table(
        ["Thông số chính", "Giá trị thiết kế"],
        [
            ["Quy mô mặt bằng", f"{geom['total_width_m']:.1f} m ({geom['num_spans']} nhịp × {geom['span_m']:.1f} m) × {geom['total_length_m']:.1f} m ({cfg.num_bays} gian × {cfg.bay_spacing_m:.1f} m)"],
            ["Diện tích sàn / mái", f"{geom['floor_area_m2']:,.1f} m² / {geom['roof_area_m2']:,.1f} m²"],
            ["Cao độ vai cột / Đỉnh mái", f"+{geom['eave_height_m']:.2f} m / +{geom['ridge_height_m']:.2f} m (dốc {geom['roof_slope_pct']:.1f}%, α={geom['roof_angle_deg']:.2f}°)"],
            ["Chân cột & Cột biên C1", f"{cfg.base_support} | H({cfg.col_h_bot_mm}→{cfg.col_h_top_mm})×{cfg.col_bf_mm}×{cfg.col_tw_mm}×{cfg.col_tf_mm} mm"],
            ["Kèo vát R1–R2", f"Nách {cfg.haunch_len_m:.1f} m | H({cfg.rafter_h_eave_mm}→{cfg.rafter_h_mid_mm}→{cfg.rafter_h_ridge_mm})×{cfg.rafter_bf_mm}×{cfg.rafter_tw_mm}×{cfg.rafter_tf_mm} mm"],
            ["Xà gồ mái & Cầu trục", f"{cfg.purlin_profile} (a={cfg.purlin_spacing_m} m) | Cầu trục: {'Có (' + str(cfg.crane_capacity_ton) + ' Tấn)' if cfg.crane_enabled else 'Không'}"],
        ],
        [0.33, 0.67],
    )

    # CHƯƠNG 2
    pdf.add_chapter("CHƯƠNG 2. TẢI TRỌNG VÀ TÁC ĐỘNG (TCVN 2737:2023)")
    pdf.add_memo(build_zamil_load_memo(info, loads))
    pdf.add_table(
        ["Loại tải trọng trên 1 khung", "Tiêu chuẩn (SLS)", "Tính toán (ULS)"],
        [
            ["Tĩnh tải mái + tự trọng kèo (DL)", f"{loads['dead_load']['q_roof_k_kN_m']:.2f} kN/m", f"{loads['dead_load']['q_roof_d_kN_m']:.2f} kN/m"],
            ["Hoạt tải mái sửa chữa (LL)", f"{loads['live_load']['q_roof_k_kN_m']:.2f} kN/m", f"{loads['live_load']['q_roof_d_kN_m']:.2f} kN/m"],
            ["Gió bốc mái W_UPLIFT_X+ (D / H / J)", f"{loads['wind_cases'][0]['q_k_kN_m']['wall_D']:+.2f} / {loads['wind_cases'][0]['q_k_kN_m']['roof_H']:+.2f} / {loads['wind_cases'][0]['q_k_kN_m']['roof_J']:+.2f}", f"{loads['wind_cases'][0]['q_d_kN_m']['wall_D']:+.2f} / {loads['wind_cases'][0]['q_d_kN_m']['roof_H']:+.2f} / {loads['wind_cases'][0]['q_d_kN_m']['roof_J']:+.2f}"],
            ["Gió hút trong W_PRESS_X+ (D / H / J)", f"{loads['wind_cases'][1]['q_k_kN_m']['wall_D']:+.2f} / {loads['wind_cases'][1]['q_k_kN_m']['roof_H']:+.2f} / {loads['wind_cases'][1]['q_k_kN_m']['roof_J']:+.2f}", f"{loads['wind_cases'][1]['q_d_kN_m']['wall_D']:+.2f} / {loads['wind_cases'][1]['q_d_kN_m']['roof_H']:+.2f} / {loads['wind_cases'][1]['q_d_kN_m']['roof_J']:+.2f}"],
        ],
        [0.44, 0.28, 0.28],
    )

    # CHƯƠNG 3
    pdf.add_chapter("CHƯƠNG 3. PHÂN TÍCH NỘI LỰC FEM 2D & KHÔNG GIAN 3D (6 DOF/NÚT)")
    pdf.add_memo(build_zamil_fem_memo(info, fem_r, f3d))
    pdf.add_table(
        ["Nhóm cấu kiện", "|M|_max (kN·m)", "TH M", "|V|_max (kN)", "N nén (kN)", "N nhổ (kN)"],
        [[g["group_label"], g["M_max_abs_kNm"], g["M_combo"], g["V_max_abs_kN"], g["N_comp_max_kN"], g["N_tens_min_kN"]] for g in fem_r["group_envelope"]],
        [0.30, 0.16, 0.12, 0.14, 0.14, 0.14],
    )
    pdf.add_subheading(f"Bảng đối chiếu chi tiết 2D vs Không gian 3D (Nguồn áp dụng: {src_lbl}):")
    pdf.add_table(
        ["Chỉ tiêu so sánh", "2D", "3D", "Chênh lệch", "Nhận xét kỹ thuật"],
        [[r["Chỉ tiêu so sánh"], r["2D"], r["3D"], f"{r['Chênh lệch (%)']:+.1f}%", r["Nhận xét kỹ thuật"]] for r in f3d["detailed_compare_2d_3d"]],
        [0.30, 0.11, 0.11, 0.13, 0.35],
    )

    from exporters.steel_report_figures import (
        render_zamil_2d_3d_compare_png,
        render_zamil_dc_and_envelope_png,
        render_zamil_moment_diagram_png,
    )
    pdf.add_png_image(render_zamil_moment_diagram_png(fem_r), "Hình 3.1. Biểu đồ Mô-men uốn M (kN·m) Khung Zamil tổ hợp ULS bất lợi nhất (kèm trị số).")
    pdf.add_png_image(render_zamil_2d_3d_compare_png(f3d), "Hình 3.2. Biểu đồ so sánh Nội lực & Chuyển vị 2D vs Không gian 3D (Khung Zamil).")

    # CHƯƠNG 4
    pdf.add_chapter("CHƯƠNG 4. KIỂM TRA BỀN – ỔN ĐỊNH (TCVN 5575:2024) & XÀ GỒ")
    pdf.add_memo(build_zamil_design_memo(info, des_r))
    pdf.add_table(
        ["Nhóm cấu kiện", "Tiết diện", "TH bất lợi", "Chi phối", "Max D/C", "KL"],
        [[g["group_label"], g["section_label"], g["gov_combo"], g["gov_mode"], f"{g['dc_ratio']:.3f}", g["status"]] for g in des_r["group_summary"]],
        [0.24, 0.22, 0.14, 0.20, 0.10, 0.10],
    )

    pdf.add_png_image(render_zamil_dc_and_envelope_png(cfg, fem_r, des_r), "Hình 4.1. Sơ đồ Mặt đứng Khung Zamil tô màu D/C & Biểu đồ tỷ số ứng suất các nhóm cấu kiện.")

    # CHƯƠNG 5
    pdf.add_chapter("CHƯƠNG 5. THIẾT KẾ LIÊN KẾT & TỔNG HỢP KHỐI LƯỢNG THÉP (BOQ)")
    pdf.add_memo(build_zamil_connections_memo(info, cb))
    pdf.add_table(
        ["Liên kết điển hình", "Bản đế / Mặt bích", "Bu-lông", "Hàn hf", "D/C", "KL"],
        [[c["name"], c["plate_label"], c["bolt_label"], f"{c['weld_hf_mm']} mm", f"{c['max_dc']:.3f}", c["status"]] for c in cb["connections"]],
        [0.26, 0.24, 0.22, 0.09, 0.10, 0.09],
    )
    from core.steel.steel_foundation_bridge import build_steel_foundation_report_rows
    _fnd_sum_z, _fnd_rows_z = build_steel_foundation_report_rows(cb.get("foundation"))
    if _fnd_rows_z:
        pdf.add_subheading("5.2. Liên thông Thiết kế Móng, Cổ móng & Đà kiềng (TCVN 9362 / 10304 / 5574)")
        pdf.add_paragraph(_fnd_sum_z)
        pdf.add_table(["Cấu kiện phần ngầm", "Kích thước / Cấu tạo", "Thông số kiểm toán & Bố trí thép", "KL"], _fnd_rows_z, [0.24, 0.24, 0.43, 0.09])
    pdf.add_paragraph(
        f"Tổng khối lượng kết cấu thép toàn nhà xưởng: {kpi['total_steel_kg']:,.1f} kg ({kpi['total_steel_ton']:.2f} tấn — định mức {kpi['total_kg_per_m2']:.1f} kg/m² sàn). "
        f"Tôn mái: {kpi['roof_sheet_m2']:,.1f} m²; Tôn vách: {kpi['wall_sheet_m2']:,.1f} m²; Bu-lông neo/CĐC: {kpi['qty_anchor_bolts']}/{kpi['qty_hs_bolts']} bộ."
    )
    pdf.add_table(
        ["STT", "Hạng mục", "Mô tả cấu kiện", "ĐVT", "Khối lượng"],
        [[r["STT"], r["Hạng mục"], r["Mô tả cấu kiện"], r["ĐVT"], f"{r['Khối lượng']:,.1f}"] for r in cb["boq_rows"]],
        [0.07, 0.15, 0.54, 0.09, 0.15],
    )
    pdf.add_signature(info)
    return pdf.build_bytes()


# ==============================================================================
# 2. XUẤT THUYẾT MINH PDF NHÀ PHỐ KHUNG THÉP + SÀN DECK (.pdf)
# ==============================================================================
def export_steel_townhouse_pdf_bytes(
    info: ProjectInfo,
    fem: Optional[Dict[str, Any]] = None,
    fem_3d: Optional[Dict[str, Any]] = None,
    design: Optional[Dict[str, Any]] = None,
    conn_boq: Optional[Dict[str, Any]] = None,
) -> bytes:
    """Xuất Thuyết minh Tính toán Kết cấu Nhà phố Khung thép + Sàn Deck đầy đủ 5 chương sang PDF (.pdf) chuẩn A4."""
    cfg: SteelTownhouseConfig = info.steel_townhouse
    fem_r = fem or run_steel_townhouse_fem(info, cfg)
    f3d = fem_3d or run_steel_townhouse_space_frame_3d(info, cfg, fem_2d=fem_r)
    des_r = design or run_steel_townhouse_design(info, fem_result=fem_r, cfg=cfg, fem_3d=f3d)
    cb = conn_boq or build_steel_townhouse_connections_and_boq(info, fem_result=fem_r, design_result=des_r)

    geom = fem_r["geom"]
    loads = fem_r["loads"]
    srv = fem_r["serviceability"]
    kpi = cb["kpi"]
    src_lbl = "Khung Không gian 3D (6 DOF/nút)" if des_r.get("force_source") == "3D" else "Khung phẳng 2D (tách X–Y)"
    org_name = str(getattr(info, "design_unit", "") or "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA").upper()

    pdf = _A4PdfCanvasBuilder("Thuyết minh Nhà phố Khung thép", info.project_name)
    pdf.add_centered(org_name, pdf.f_org, COL_TEXT, line_h=28, gap_after=4)
    pdf.add_centered("THUYẾT MINH TÍNH TOÁN KẾT CẤU NHÀ PHỐ KHUNG THÉP & SÀN DECK", pdf.f_title, COL_NAVY, line_h=34, gap_after=4)
    pdf.add_centered(f"Công trình: {info.project_name} — Địa điểm: {info.address or info.location}", pdf.f_sub, COL_MUTED, line_h=26, gap_after=10)

    # CHƯƠNG 1
    pdf.add_chapter("CHƯƠNG 1. CƠ SỞ THIẾT KẾ, QUY MÔ & VẬT LIỆU")
    pdf.add_paragraph(
        f"Tiêu chuẩn áp dụng: TCVN 5575:2024 (Kết cấu thép), TCVN 2737:2023 (Tải trọng), TCVN 5574:2018 (Bê tông sàn Deck), TCVN 6084:2012. "
        f"Cấp công trình: {resolve_effective_building_grade(info)}. Nguồn nội lực thiết kế áp dụng: {src_lbl}. "
        f"Vật liệu khung thép: {cfg.steel_grade} (f = {des_r['material']['f_MPa']:.0f} MPa, E = {des_r['material']['E_MPa']:,.0f} MPa)."
    )
    pdf.add_table(
        ["Thông số chính", "Giá trị thiết kế"],
        [
            ["Quy mô tầng & Chiều cao", f"{geom['num_stories']} tầng nổi (Tổng cao H={geom['total_height_m']:.2f} m; T1={cfg.story_h1_m} m, điển hình={cfg.story_htyp_m} m)"],
            ["Kích thước lưới trục", f"Mặt tiền X={geom['width_x_m']:.1f} m ({geom['num_bays_x']} nhịp) × Sâu Y={geom['total_length_y_m']:.1f} m ({geom['num_bays_y']} gian × {geom['bay_y_m']:.1f} m)"],
            ["Tổng DT sàn Deck", f"{geom['total_floor_area_m2']:,.1f} m² (kèm ban công mặt tiền {geom['balcony_front_m']:.1f} m từ T2)"],
            ["Tiết diện Thép hình", f"Cột: {cfg.col_profile} | Dầm chính X: {cfg.main_beam_profile} | Dầm dọc Y: {cfg.tie_beam_profile} | Dầm phụ: {cfg.sec_beam_profile}"],
            ["Cấu tạo Sàn Deck", f"{cfg.deck_profile}, t={cfg.deck_thick_mm} mm, tổng dày h={geom['slab_total_h_mm']} mm (BT {cfg.concrete_grade}, lưới {cfg.mesh_rebar}), Ld={geom['deck_span_m']:.2f} m"],
            ["Liên hợp & Chân cột", f"{'Liên hợp Stud Ø' + str(cfg.stud_diam_mm) + '×' + str(cfg.stud_height_mm) + ' a' + str(cfg.stud_spacing_mm) if cfg.is_composite else 'Không liên hợp'} | Chân cột: {cfg.base_support}"],
        ],
        [0.32, 0.68],
    )

    # CHƯƠNG 2
    pdf.add_chapter("CHƯƠNG 2. TẢI TRỌNG SÀN DECK & GIÓ TẦNG 2 PHƯƠNG (TCVN 2737:2023)")
    pdf.add_memo(build_steel_townhouse_load_memo(info, loads))
    pdf.add_table(
        ["Tầng", "Cao độ z (m)", "Gió X ULS (kN)", "Gió X / khung", "Gió Y ULS (kN)", "Gió Y / khung"],
        [[r["story_name"], r["z_top_m"], r["Fx_total_d_kN"], r["Fx_frame_d_kN"], r["Fy_total_d_kN"], r["Fy_frame_d_kN"]] for r in loads["story_wind_rows"]],
        [0.24, 0.14, 0.16, 0.15, 0.16, 0.15],
    )

    # CHƯƠNG 3
    pdf.add_chapter("CHƯƠNG 3. PHÂN TÍCH FEM 2 PHƯƠNG X–Y & KHÔNG GIAN 3D (6 DOF/NÚT)")
    pdf.add_memo(build_steel_townhouse_fem_memo(info, fem_r, f3d))
    pdf.add_table(
        ["Tầng", "CV X (mm)", "Lệch X (mm)", "CV Y (mm)", "Lệch Y (mm)", "GH [h/300]"],
        [[sx["story_name"], sx["disp_mm"], sx["drift_mm"], sy["disp_mm"], sy["drift_mm"], sx["drift_limit_mm"]] for sx, sy in zip(srv["story_drifts_x"], srv["story_drifts_y"])],
        [0.25, 0.15, 0.15, 0.15, 0.15, 0.15],
    )
    pdf.add_subheading(f"Bảng đối chiếu chi tiết 2D vs Không gian 3D (Nguồn áp dụng: {src_lbl}):")
    pdf.add_table(
        ["Chỉ tiêu so sánh", "2D", "3D", "Chênh lệch", "Nhận xét kỹ thuật"],
        [[r["Chỉ tiêu so sánh"], r["2D"], r["3D"], f"{r['Chênh lệch (%)']:+.1f}%", r["Nhận xét kỹ thuật"]] for r in f3d["detailed_compare_2d_3d"]],
        [0.30, 0.11, 0.11, 0.13, 0.35],
    )

    from exporters.steel_report_figures import (
        render_townhouse_2d_3d_compare_png,
        render_townhouse_frame_dc_png,
        render_townhouse_moment_diagram_png,
    )
    pdf.add_png_image(render_townhouse_moment_diagram_png(fem_r), "Hình 3.1. Biểu đồ Mô-men uốn M (kN·m) Khung X Nhà phố Thép tổ hợp ULS bất lợi nhất (kèm trị số).")
    pdf.add_png_image(render_townhouse_2d_3d_compare_png(f3d), "Hình 3.2. Biểu đồ so sánh Nội lực & Chuyển vị 2D X–Y vs Không gian 3D (Nhà phố Khung thép).")

    # CHƯƠNG 4
    pdf.add_chapter("CHƯƠNG 4. THIẾT KẾ SÀN DECK, DẦM LIÊN HỢP & CỘT 2 PHƯƠNG (TCVN 5575:2024)")
    pdf.add_memo(build_steel_townhouse_design_memo(info, des_r))
    pdf.add_table(
        ["Cấu kiện dầm", "Tiết diện", "M+/M- (kN·m)", "V (kN)", "Võng (mm)", "D/C", "KL"],
        [[b["label"], b["profile"], f"{b['M_pos_kNm']}/{b['M_neg_kNm']}", b["V_max_kN"], f"{b['defl_mm']}/{b['defl_lim_mm']}", f"{b['max_dc']:.3f}", b["status"]] for b in des_r["beam_checks"]],
        [0.24, 0.19, 0.15, 0.10, 0.14, 0.09, 0.09],
    )
    pdf.add_table(
        ["Tầng (Cột 2P)", "Tiết diện", "TH bất lợi", "N (kN)", "Mx / My", "φx / φy", "D/C", "KL"],
        [[c["story_name"], c["profile"], c["gov_combo"], c["N_kN"], f"{c['Mx_kNm']}/{c['My_kNm']}", f"{c['phi_x']:.2f}/{c['phi_y']:.2f}", f"{c['dc_ratio']:.3f}", c["status"]] for c in des_r["column_checks"]],
        [0.16, 0.17, 0.14, 0.10, 0.16, 0.11, 0.08, 0.08],
    )

    pdf.add_png_image(render_townhouse_frame_dc_png(cfg, fem_r, des_r), "Hình 4.1. Sơ đồ Mặt đứng tô màu D/C từng tầng & Đường cong chuyển vị ngang X–Y vs [H/300].")

    from core.steel.townhouse_seismic_vibration import build_townhouse_seismic_vib_report_rows
    _sv_sum_p, _sv_rows_p = build_townhouse_seismic_vib_report_rows(des_r)
    if _sv_rows_p:
        pdf.add_subheading("4.2. Dao động bước chân Sàn Deck (AISC DG11), Động đất TCVN 9386 & Lỗ mở")
        pdf.add_paragraph(_sv_sum_p)
        pdf.add_table(["Hạng mục nâng cao", "Thông số tính toán", "Kiểm tra giới hạn", "KL"], _sv_rows_p, [0.28, 0.34, 0.28, 0.10])

    # CHƯƠNG 5
    pdf.add_chapter("CHƯƠNG 5. THIẾT KẾ LIÊN KẾT & BÓC TÁCH KHỐI LƯỢNG (BOQ)")
    pdf.add_memo(build_steel_townhouse_connections_memo(info, cb))
    pdf.add_table(
        ["Liên kết điển hình", "Bản đế / Mặt bích / Bản mã", "Bu-lông", "D/C", "KL"],
        [[c["name"], c["plate_label"], c["bolt_label"], f"{c['max_dc']:.3f}", c["status"]] for c in cb["connections"]],
        [0.28, 0.28, 0.24, 0.10, 0.10],
    )
    from core.steel.steel_foundation_bridge import build_steel_foundation_report_rows
    _fnd_sum_t, _fnd_rows_t = build_steel_foundation_report_rows(cb.get("foundation"))
    if _fnd_rows_t:
        pdf.add_subheading("5.2. Liên thông Thiết kế Móng, Cổ móng & Đà kiềng (TCVN 9362 / 10304 / 5574)")
        pdf.add_paragraph(_fnd_sum_t)
        pdf.add_table(["Cấu kiện phần ngầm", "Kích thước / Cấu tạo", "Thông số kiểm toán & Bố trí thép", "KL"], _fnd_rows_t, [0.24, 0.24, 0.43, 0.09])
    pdf.add_paragraph(
        f"Tổng khối lượng khung thép + bản mã: {kpi['frame_steel_kg']:,.1f} kg ({kpi['frame_steel_ton']:.2f} tấn — định mức {kpi['frame_kg_per_m2']:.1f} kg/m² sàn). "
        f"Tôn sàn Deck: {kpi['deck_sheet_m2']:,.1f} m²; Bê tông Deck: {kpi['deck_conc_m3']:.2f} m³; Đinh Stud: {kpi['qty_studs']} cái."
    )
    pdf.add_table(
        ["STT", "Hạng mục", "Mô tả cấu kiện", "ĐVT", "Khối lượng"],
        [[r["STT"], r["Hạng mục"], r["Mô tả cấu kiện"], r["ĐVT"], f"{r['Khối lượng']:,.1f}"] for r in cb["boq_rows"]],
        [0.07, 0.15, 0.54, 0.09, 0.15],
    )
    pdf.add_signature(info)
    return pdf.build_bytes()
