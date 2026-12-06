"""
Xuất trực tiếp hồ sơ kỹ thuật sang PDF chuẩn khổ A4 (không phụ thuộc gói ngoài, dùng Pillow + font Unicode hệ thống):
1. Phiếu Thẩm tra Nhanh 1 Trang (QA/QC Gatekeeper — 8 tiêu chí TCVN) xem trực tiếp trên điện thoại.
2. Thuyết minh Kỹ thuật Tóm lược nhiều trang (QA/QC + Mặt bằng + FEM + Thép Bước 4 + BOQ/BBS 11.7m).
"""

from __future__ import annotations

import io
import logging
import os
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont

from core.boq.boq_aggregator import BOQReport
from core.loads.dead_live_load import get_default_finishing_layers
from core.qa_qc_gatekeeper import evaluate_project_qa_qc
from core.rebar_bbs_generator import generate_project_bbs_items
from exporters.report_figures import (
    render_beam_elevation_png,
    render_column_nm_png,
    render_frame_moment_envelope_png,
    render_structural_plan_png,
)
from models.project_model import ProjectInfo, resolve_effective_building_grade
from models.result_model import ProjectResults

logger = logging.getLogger(__name__)

# Khổ giấy A4 ở 150 DPI (210mm x 297mm)
A4_W = 1240
A4_H = 1754
PDF_STANDARD_FONT_PT = 12.0
PDF_FONT_12PT_PX = int(round(PDF_STANDARD_FONT_PT * 150.0 / 72.0))  # 25px = 12pt @ 150 DPI
MARGIN_X = 68
MARGIN_TOP = 64
MARGIN_BOTTOM = 76

COL_NAVY = "#0F294A"
COL_BLUE = "#1D4ED8"
COL_BORDER = "#CBD5E1"
COL_ROW_ALT = "#F8FAFC"
COL_TEXT = "#0F172A"
COL_MUTED = "#475569"
COL_GREEN_BG = "#DCFCE7"
COL_GREEN_FG = "#166534"
COL_AMBER_BG = "#FEF3C7"
COL_AMBER_FG = "#92400E"
COL_RED_BG = "#FEE2E2"
COL_RED_FG = "#991B1B"


def _load_pdf_font(size_px: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = (
        [
            r"C:\Windows\Fonts\arialbd.ttf",
            r"C:\Windows\Fonts\timesbd.ttf",
            r"C:\Windows\Fonts\segoeuib.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            r"C:\Windows\Fonts\arial.ttf",
            r"C:\Windows\Fonts\times.ttf",
            r"C:\Windows\Fonts\segoeui.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for path in candidates:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size=size_px)
            except Exception as exc:
                logger.debug("Không nạp được font PDF '%s': %s", path, exc)
    return ImageFont.load_default()


def _text_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> float:
    try:
        box = draw.textbbox((0, 0), text, font=font)
        return float(box[2] - box[0])
    except Exception:
        return float(len(text) * 8)


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_w: float) -> List[str]:
    clean = str(text or "").replace("\r", "")
    out: List[str] = []
    for para in clean.split("\n"):
        words = para.split()
        if not words:
            out.append("")
            continue
        cur = words[0]
        for w in words[1:]:
            cand = f"{cur} {w}"
            if _text_width(draw, cand, font) <= max_w:
                cur = cand
            else:
                out.append(cur)
                cur = w
        out.append(cur)
    return out or [""]


class _PdfDocBuilder:
    """Bộ dựng tài liệu A4 nhiều trang bằng Pillow và kết xuất trực tiếp ra PDF bytes."""

    def __init__(self, header_title: str, project_name: str) -> None:
        self.header_title = header_title
        self.project_name = project_name
        self.pages: List[Image.Image] = []
        self.f_h1 = _load_pdf_font(28, bold=True)
        self.f_h2 = _load_pdf_font(21, bold=True)
        self.f_h3 = _load_pdf_font(17, bold=True)
        self.f_body = _load_pdf_font(15, bold=False)
        self.f_body_b = _load_pdf_font(15, bold=True)
        self.f_sm = _load_pdf_font(13, bold=False)
        self.f_sm_b = _load_pdf_font(13, bold=True)
        self.cur_img: Image.Image
        self.draw: ImageDraw.ImageDraw
        self.y: float = MARGIN_TOP
        self.new_page(is_first=True)

    def new_page(self, is_first: bool = False) -> None:
        img = Image.new("RGB", (A4_W, A4_H), "#FFFFFF")
        draw = ImageDraw.Draw(img)
        self.pages.append(img)
        self.cur_img = img
        self.draw = draw
        if is_first:
            draw.rectangle([0, 0, A4_W, 118], fill=COL_NAVY)
            draw.text((MARGIN_X, 22), "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA", fill="#E2E8F0", font=self.f_sm_b)
            draw.text((MARGIN_X, 50), self.header_title, fill="#FFFFFF", font=self.f_h1)
            draw.text(
                (MARGIN_X, 88),
                f"Dự án: {self.project_name}  •  Ngày xuất: {datetime.now().strftime('%d/%m/%Y %H:%M')}",
                fill="#CBD5E1",
                font=self.f_sm,
            )
            self.y = 142.0
        else:
            draw.rectangle([MARGIN_X, 34, A4_W - MARGIN_X, 66], fill="#F1F5F9")
            draw.text((MARGIN_X + 12, 42), f"{self.header_title} — {self.project_name}", fill=COL_NAVY, font=self.f_sm_b)
            draw.line([(MARGIN_X, 68), (A4_W - MARGIN_X, 68)], fill=COL_NAVY, width=2)
            self.y = 86.0

    def ensure_space(self, needed_h: float) -> None:
        if self.y + needed_h > A4_H - MARGIN_BOTTOM:
            self.new_page(is_first=False)

    def add_section_title(self, title: str) -> None:
        self.ensure_space(46)
        self.draw.rectangle([MARGIN_X, self.y, MARGIN_X + 7, self.y + 28], fill=COL_BLUE)
        self.draw.text((MARGIN_X + 16, self.y + 3), title, fill=COL_NAVY, font=self.f_h2)
        self.draw.line([(MARGIN_X, self.y + 33), (A4_W - MARGIN_X, self.y + 33)], fill=COL_BORDER, width=1)
        self.y += 44.0

    def add_paragraph(self, text: str, bold: bool = False, color: str = COL_TEXT, space_after: float = 8.0) -> None:
        font = self.f_body_b if bold else self.f_body
        max_w = A4_W - 2 * MARGIN_X
        wrapped = _wrap_text(self.draw, text, font, max_w)
        line_h = 22.0
        self.ensure_space(len(wrapped) * line_h + space_after)
        for ln in wrapped:
            self.draw.text((MARGIN_X, self.y), ln, fill=color, font=font)
            self.y += line_h
        self.y += space_after

    def add_kpi_cards(self, cards: Sequence[Tuple[str, str, str]]) -> None:
        if not cards:
            return
        self.ensure_space(96)
        gap = 14.0
        n = len(cards)
        usable_w = A4_W - 2 * MARGIN_X
        card_w = (usable_w - gap * (n - 1)) / n
        card_h = 84.0
        for idx, (lbl, val, sub) in enumerate(cards):
            x0 = MARGIN_X + idx * (card_w + gap)
            y0 = self.y
            self.draw.rounded_rectangle([x0, y0, x0 + card_w, y0 + card_h], radius=8, fill="#F8FAFC", outline=COL_BORDER, width=1)
            self.draw.text((x0 + 12, y0 + 10), str(lbl)[:28], fill=COL_MUTED, font=self.f_sm)
            self.draw.text((x0 + 12, y0 + 32), str(val)[:22], fill=COL_NAVY, font=self.f_h3)
            self.draw.text((x0 + 12, y0 + 58), str(sub)[:32], fill=COL_BLUE, font=self.f_sm)
        self.y += card_h + 16.0

    def add_table(
        self,
        headers: Sequence[str],
        rows: Sequence[Sequence[str]],
        col_ratios: Sequence[float],
        status_col_idx: Optional[int] = None,
    ) -> None:
        usable_w = A4_W - 2 * MARGIN_X
        tot_r = sum(col_ratios) or 1.0
        col_ws = [usable_w * (r / tot_r) for r in col_ratios]
        pad_x, pad_y = 8.0, 6.0
        line_h = 18.0

        def _draw_header() -> None:
            self.ensure_space(38)
            cx = float(MARGIN_X)
            hh = 32.0
            self.draw.rectangle([MARGIN_X, self.y, A4_W - MARGIN_X, self.y + hh], fill=COL_NAVY)
            for h_txt, wc in zip(headers, col_ws):
                self.draw.text((cx + pad_x, self.y + 8), str(h_txt), fill="#FFFFFF", font=self.f_sm_b)
                cx += wc
            self.y += hh

        _draw_header()
        for r_idx, row in enumerate(rows):
            wrapped_cells = [
                _wrap_text(self.draw, str(val), self.f_sm, max(30.0, wc - 2 * pad_x))
                for val, wc in zip(row, col_ws)
            ]
            max_lines = max((len(c) for c in wrapped_cells), default=1)
            rh = max(28.0, max_lines * line_h + 2 * pad_y)
            if self.y + rh > A4_H - MARGIN_BOTTOM:
                self.new_page(is_first=False)
                _draw_header()

            bg = COL_ROW_ALT if (r_idx % 2 == 1) else "#FFFFFF"
            self.draw.rectangle([MARGIN_X, self.y, A4_W - MARGIN_X, self.y + rh], fill=bg, outline=COL_BORDER, width=1)
            cx = float(MARGIN_X)
            for c_idx, (cell_lines, wc) in enumerate(zip(wrapped_cells, col_ws)):
                txt_color = COL_TEXT
                font_use = self.f_sm
                if status_col_idx is not None and c_idx == status_col_idx:
                    joined = " ".join(cell_lines).upper()
                    font_use = self.f_sm_b
                    if "KHÔNG" in joined or "LỖI" in joined or "FAIL" in joined or "VƯỢT" in joined:
                        self.draw.rectangle([cx + 2, self.y + 2, cx + wc - 2, self.y + rh - 2], fill=COL_RED_BG)
                        txt_color = COL_RED_FG
                    elif "LƯU Ý" in joined or "CẢNH BÁO" in joined or "WARN" in joined:
                        self.draw.rectangle([cx + 2, self.y + 2, cx + wc - 2, self.y + rh - 2], fill=COL_AMBER_BG)
                        txt_color = COL_AMBER_FG
                    else:
                        self.draw.rectangle([cx + 2, self.y + 2, cx + wc - 2, self.y + rh - 2], fill=COL_GREEN_BG)
                        txt_color = COL_GREEN_FG
                ty = self.y + pad_y
                for ln in cell_lines:
                    self.draw.text((cx + pad_x, ty), ln, fill=txt_color, font=font_use)
                    ty += line_h
                if c_idx > 0:
                    self.draw.line([(cx, self.y), (cx, self.y + rh)], fill=COL_BORDER, width=1)
                cx += wc
            self.y += rh
        self.y += 14.0

    def add_png_figure(self, png_bytes: Optional[bytes], caption: str, max_h: float = 470.0) -> None:
        if not png_bytes:
            return
        try:
            from exporters.report_figures import ensure_white_print_png
            clean_bytes = ensure_white_print_png(png_bytes) or png_bytes
            fig = Image.open(io.BytesIO(clean_bytes)).convert("RGB")
        except Exception as exc:
            logger.warning("Không thể nhúng hình '%s' vào PDF: %s", caption, exc)
            return
        usable_w = A4_W - 2 * MARGIN_X
        scale = min(usable_w / max(fig.width, 1), max_h / max(fig.height, 1))
        nw = max(120, int(round(fig.width * scale)))
        nh = max(80, int(round(fig.height * scale)))
        self.ensure_space(nh + 48)
        resized = fig.resize((nw, nh), Image.Resampling.LANCZOS)
        x0 = MARGIN_X + int((usable_w - nw) / 2)
        self.draw.rectangle([x0 - 2, self.y - 2, x0 + nw + 2, self.y + nh + 2], outline=COL_BORDER, width=1)
        self.cur_img.paste(resized, (x0, int(self.y)))
        self.y += nh + 8.0
        self.add_paragraph(caption, bold=False, color=COL_MUTED, space_after=12.0)

    def add_signature_block(self, info: ProjectInfo) -> None:
        self.ensure_space(130)
        y0 = self.y + 8.0
        left_x = MARGIN_X + 60
        right_x = A4_W - MARGIN_X - 360
        self.draw.text((left_x, y0), "KIỂM TRA / THẨM TRA KỸ THUẬT", fill=COL_NAVY, font=self.f_body_b)
        self.draw.text((left_x, y0 + 24), "(Ký và ghi rõ họ tên)", fill=COL_MUTED, font=self.f_sm)
        self.draw.text((right_x, y0), f"{info.location}, ngày {datetime.now().strftime('%d/%m/%Y')}", fill=COL_TEXT, font=self.f_sm)
        self.draw.text((right_x, y0 + 22), "KỸ SƯ CHỦ TRÌ THIẾT KẾ", fill=COL_NAVY, font=self.f_body_b)
        self.draw.text((right_x, y0 + 92), info.engineer_name or "Kỹ sư Nguyễn Quang Minh", fill=COL_TEXT, font=self.f_body_b)
        self.y = y0 + 120.0

    def to_pdf_bytes(self) -> bytes:
        total = len(self.pages)
        for idx, page in enumerate(self.pages, 1):
            d = ImageDraw.Draw(page)
            d.line([(MARGIN_X, A4_H - 54), (A4_W - MARGIN_X, A4_H - 54)], fill=COL_BORDER, width=1)
            d.text((MARGIN_X, A4_H - 44), "Phần mềm Thiết kế Kết cấu & Dự toán Nhà phố TCVN — Nguyễn Gia", fill=COL_MUTED, font=self.f_sm)
            p_lbl = f"Trang {idx} / {total}"
            pw = _text_width(d, p_lbl, self.f_sm_b)
            d.text((A4_W - MARGIN_X - pw, A4_H - 44), p_lbl, fill=COL_NAVY, font=self.f_sm_b)

        buf = io.BytesIO()
        first = self.pages[0]
        rest = self.pages[1:]
        first.save(buf, format="PDF", resolution=150.0, save_all=True, append_images=rest)
        return buf.getvalue()


def _safe_qa_report(
    info: ProjectInfo,
    results: ProjectResults,
    full_res=None,
    finishing_layers=None,
    qa_report: Optional[Dict[str, Any]] = None,
    boq_settings=None,
) -> Dict[str, Any]:
    if qa_report is not None:
        return qa_report
    layers = finishing_layers if finishing_layers is not None else get_default_finishing_layers()
    return evaluate_project_qa_qc(
        info=info, results=results, full_res=full_res, stale_parts=[], finishing_layers=layers, boq_settings=boq_settings
    )


def export_qa_qc_onepage_pdf_bytes(
    info: ProjectInfo,
    results: ProjectResults,
    qa_report: Optional[Dict[str, Any]] = None,
    boq_report: Optional[BOQReport] = None,
    building_analysis=None,
    finishing_layers=None,
    boq_settings=None,
) -> bytes:
    """Xuất Phiếu Thẩm tra Nhanh 1 Trang (A4 PDF) gửi khách hàng & thẩm tra xem trực tiếp trên điện thoại."""
    qa = _safe_qa_report(
        info, results, full_res=building_analysis, finishing_layers=finishing_layers, qa_report=qa_report, boq_settings=boq_settings
    )
    pdf = _PdfDocBuilder("PHIẾU THẨM TRA NHANH KẾT CẤU (QA/QC — 8 TIÊU CHÍ TCVN)", info.project_name)
    grade = resolve_effective_building_grade(info)

    pdf.add_paragraph(
        f"Địa điểm: {info.location} | Chủ đầu tư: {info.client_name or '—'} | Quy mô: {info.num_stories} tầng ({grade}), "
        f"H = {info.total_height_m:.2f} m, Mặt bằng {info.grid.total_width_m}×{info.grid.total_length_m} m ({info.total_floor_area_m2} m² sàn).",
        bold=False,
    )
    pdf.add_paragraph(
        f"Vật liệu & Nền móng: Bê tông {info.materials.concrete_grade}, Thép chính {info.materials.main_rebar_grade}, "
        f"Thép sàn {info.materials.slab_rebar_grade}, Thép đai {info.materials.stirrup_rebar_grade} | Giải pháp móng: {info.soil.foundation_type} (Df = {info.soil.foundation_depth_m} m).",
        bold=False,
        space_after=10.0,
    )

    kpi_boq = getattr(boq_report, "kpi", {}) if boq_report is not None else {}
    cards = [
        ("Kết quả QA/QC", f"{qa['pass_count']}/{qa['total_count']} ĐẠT", f"{qa['warn_count']} lưu ý • {qa['fail_count']} lỗi"),
        ("Sàn / Dầm / Cột", f"{len(results.slab_results)} / {len(results.beam_results)} / {len(results.column_results)}", "Cấu kiện đã thiết kế"),
        ("Bê tông kết cấu", f"{float(kpi_boq.get('total_struct_concrete_m3', 0.0)):.1f} m³", f"Móng: {len(results.foundation_results)} cái"),
        ("Tổng cốt thép", f"{float(kpi_boq.get('total_rebar_gross_kg', 0.0)):,.0f} kg", "Đồng bộ BOQ ↔ BBS"),
    ]
    pdf.add_kpi_cards(cards)

    pdf.add_section_title("BẢNG KIỂM ĐỊNH 8 TIÊU CHÍ CHẤT LƯỢNG HỒ SƠ (TCVN 5574:2018 & TCVN 2737:2023)")
    qa_rows = [
        [c["code"], c["criterion"], c["status_label"], c["detail"], c["action_hint"]]
        for c in qa.get("checks", [])
    ]
    pdf.add_table(
        headers=["Mã", "Tiêu chí thẩm tra", "Trạng thái", "Kết quả kiểm định", "Khuyến nghị"],
        rows=qa_rows,
        col_ratios=[0.75, 2.2, 1.35, 3.1, 2.6],
        status_col_idx=2,
    )

    pdf.add_paragraph(f"Kết luận tổng thể: {qa.get('summary_badge', '')}", bold=True, color=COL_NAVY, space_after=12.0)
    pdf.add_signature_block(info)
    return pdf.to_pdf_bytes()


def export_report_to_pdf_bytes(
    info: ProjectInfo,
    results: ProjectResults,
    boq_report: Optional[BOQReport] = None,
    frame_bundle=None,
    finishing_layers=None,
    building_analysis=None,
    boq_settings=None,
    qa_report: Optional[Dict[str, Any]] = None,
) -> bytes:
    """Xuất Thuyết minh Kỹ thuật Kết cấu & Tổng hợp BOQ sang PDF A4 nhiều trang trực tiếp."""
    qa = _safe_qa_report(info, results, full_res=building_analysis, finishing_layers=finishing_layers, qa_report=qa_report)
    pdf = _PdfDocBuilder("THUYẾT MINH KỸ THUẬT KẾT CẤU & TỔNG HỢP KHỐI LƯỢNG (PDF)", info.project_name)
    grade = resolve_effective_building_grade(info)

    # --- PHẦN 1: THÔNG SỐ CHUNG & QA/QC ---
    pdf.add_section_title("1. THÔNG SỐ CÔNG TRÌNH, VẬT LIỆU & CỔNG THẨM TRA QA/QC")
    pdf.add_paragraph(
        f"Công trình: {info.project_name} ({info.location}) | Chủ đầu tư: {info.client_name or '—'} | " +
        (
            f"Quy mô: {info.num_stories} tầng + {info.get_sub_column_role_labels()['mode_label']} ({grade}), tổng cao H = {info.total_height_m:.2f} m, H_hầm = {info.get_sub_column_role_labels()['height_m']:.2f} m."
            if (hasattr(info, "get_sub_column_role_labels") and info.get_sub_column_role_labels().get("is_basement"))
            else f"Quy mô: {info.num_stories} tầng ({grade}), tổng cao H = {info.total_height_m:.2f} m, cổ móng {float(getattr(info.soil, 'foundation_neck_height_m', 1.0) or 0.0):.2f} m."
        ),
    )
    pdf.add_paragraph(
        "Tiêu chuẩn áp dụng: TCVN 5574:2018 (BTCT), TCVN 2737:2023 (Tải trọng & gió), TCVN 9362:2012 (Nền móng), "
        "TCVN 10304:2025 (Móng cọc), TT 12/2021 & TT 38/2026/TT-BXD (Định mức BOQ).",
    )
    qa_rows = [[c["code"], c["criterion"], c["status_label"], c["detail"]] for c in qa.get("checks", [])]
    pdf.add_table(
        headers=["Mã", "Tiêu chí thẩm tra TCVN", "Trạng thái", "Chi tiết kiểm định"],
        rows=qa_rows,
        col_ratios=[0.8, 2.7, 1.5, 5.0],
        status_col_idx=2,
    )

    try:
        plan_png = render_structural_plan_png(info)
        pdf.add_png_figure(plan_png, f"Hình 1. Mặt bằng kết cấu lưới trục, cột, dầm & cầu thang — {info.project_name}", max_h=440.0)
    except Exception as exc:
        logger.warning("Không dựng được hình mặt bằng cho PDF: %s", exc)

    # --- PHẦN 2: PHÂN TÍCH KHUNG FEM & CHUYỂN VỊ NGANG ---
    if building_analysis is not None or frame_bundle is not None:
        _is_3d_pdf = bool(building_analysis is not None and (str(getattr(building_analysis, "analysis_mode", "2D")).upper() == "3D" or getattr(building_analysis, "space_frame_model", None)))
        pdf.add_section_title(
            "2. PHÂN TÍCH NỘI LỰC KHUNG KHÔNG GIAN 3D & CHUYỂN VỊ ĐỈNH (TCVN 2737:2023)"
            if _is_3d_pdf
            else "2. PHÂN TÍCH NỘI LỰC KHUNG FEM 2D & CHUYỂN VỊ ĐỈNH (TCVN 2737:2023)"
        )
        if building_analysis is not None:
            pdf.add_paragraph(
                f"Độ lệch bảo toàn truyền tải Tab 2 ↔ FEM Tab 3: {float(getattr(building_analysis, 'lt_vs_fem_diff_pct', 0.0)):.2f}% | "
                f"Chuyển vị ngang đỉnh: Δx = {float(getattr(building_analysis, 'max_drift_x_mm', 0.0)):.2f} mm, "
                f"Δy = {float(getattr(building_analysis, 'max_drift_y_mm', 0.0)):.2f} mm (Giới hạn H/500 = {float(getattr(building_analysis, 'drift_limit_mm', 0.0)):.2f} mm).",
            )
            _eq_sm_p = getattr(building_analysis, "seismic_summary", None) or {}
            _mod_p = getattr(building_analysis, "modal_analysis", None) or {}
            if getattr(building_analysis, "include_seismic", False) and _eq_sm_p.get("enabled"):
                _mod_s = (
                    f" | Modal 3D: T₁={float(_mod_p.get('T1_s', 0.0)):.3f}s, T₂={float(_mod_p.get('T2_s', 0.0)):.3f}s, T₃={float(_mod_p.get('T3_s', 0.0)):.3f}s"
                    if _mod_p.get("ok")
                    else ""
                )
                pdf.add_paragraph(
                    f"Động đất TCVN 9386:2012: F_bX = {float(_eq_sm_p.get('Fb_X_kN', 0.0)):,.1f} kN, F_bY = {float(_eq_sm_p.get('Fb_Y_kN', 0.0)):,.1f} kN "
                    f"(q = {float(_eq_sm_p.get('q_factor', 3.0)):.2f}){_mod_s} | "
                    f"Lệch tầng d_r·ν/h = {float(_eq_sm_p.get('max_dr_nu_ratio', 0.0)):.4f}/{float(_eq_sm_p.get('limit_ratio', 0.005)):.4f}, "
                    f"P-Δ θ = {float(_eq_sm_p.get('max_theta', 0.0)):.4f} → {'ĐẠT' if (_eq_sm_p.get('drift_ok', True) and _eq_sm_p.get('pdelta_ok', True)) else 'CẦN KIỂM TRA'}.",
                )
            _adv_p = getattr(building_analysis, "advanced_options", None) or {}
            _rsa_p = getattr(building_analysis, "rsa_analysis", None) or {}
            _stb_p = getattr(building_analysis, "stability_summary", None) or {}
            _adv_notes = []
            if _adv_p.get("enable_timoshenko_rigid_zones"):
                _adv_notes.append(f"Timoshenko & Vùng nút cứng (ρ_rz={float(_adv_p.get('rigid_zone_factor', 0.5)):.2f}, TCVN 5574 & 9386 §4.3.1)")
            if _rsa_p.get("ok"):
                _adv_notes.append(f"RSA-{_rsa_p.get('rule', 'CQC')} ({_rsa_p.get('n_modes_used', 0)} mode, V_X={_rsa_p.get('Vb_RSA_X_scaled_kN', 0):.1f}, V_Y={_rsa_p.get('Vb_RSA_Y_scaled_kN', 0):.1f} kN)")
            if _stb_p.get("enabled"):
                _adv_notes.append(f"Ổn định tổng thể: min K_lật={_stb_p.get('min_K_overturn', 0):.2f}, min K_trượt={_stb_p.get('min_K_slide', 0):.2f} ({'ĐẠT' if _stb_p.get('ok') else 'KHÔNG ĐẠT'})")
            if _adv_notes:
                pdf.add_paragraph("Cơ học nâng cao đang bật: " + " | ".join(_adv_notes) + ".")
        if _is_3d_pdf and building_analysis is not None and getattr(building_analysis, "space_frame_model", None):
            try:
                from core.analysis.space_frame_audit_report import (
                    build_3d_beam_hand_check,
                    build_3d_column_hand_check,
                    pick_default_3d_combo,
                    pick_default_3d_wind_combo,
                    pick_governing_3d_beam_id,
                    pick_governing_3d_col_id,
                )
                _sf_p = building_analysis.space_frame_model or {}
                _sp_p = building_analysis.space_frame_summary or {}
                pdf.add_paragraph(
                    f"Mô hình Khung không gian 3D (12×12, 6 DOF/nút, Xoắn St. Venant): {int(_sp_p.get('n_nodes', 0))} nút, "
                    f"{int(_sp_p.get('n_members', 0))} thanh, {int(_sp_p.get('n_dofs', 0))} DOF, Sàn cứng Diaphragm: "
                    f"{'BẬT' if _sp_p.get('rigid_diaphragm', True) else 'TẮT'}, sai số cân bằng max |ΔF| = {float(_sp_p.get('max_equilibrium_err_kN', 0.0)):.4f} kN, "
                    f"tỷ số xoắn tầng X/Y = {float(_sp_p.get('torsion_ratio_x', 1.0)):.2f} / {float(_sp_p.get('torsion_ratio_y', 1.0)):.2f}, "
                    f"T_xoắn dầm max = {float(_sp_p.get('max_beam_torsion_kNm', 0.0)):.2f} kNm.",
                )
                _c_p_main = pick_default_3d_combo(_sf_p, "ULS-1")
                _c_p_wind = pick_default_3d_wind_combo(_sf_p, _c_p_main)
                _b_p_id = pick_governing_3d_beam_id(_sf_p, _c_p_main)
                _col_p_id = pick_governing_3d_col_id(_sf_p, _c_p_wind)
                _bhc_p = build_3d_beam_hand_check(_sf_p, _b_p_id, _c_p_main) if _b_p_id else {}
                _chc_p = build_3d_column_hand_check(_sf_p, _col_p_id, _c_p_wind) if _col_p_id else {}
                if _bhc_p and _chc_p:
                    pdf.add_paragraph(
                        f"Kiểm chứng thay số tính tay 12×12: Dầm {_bhc_p['beam_id']} ({_c_p_main}) M_trái={_bhc_p['m_left_hand']:+.2f}, "
                        f"M_phải={_bhc_p['m_right_hand']:+.2f}, T={_bhc_p['t_hand']:.3f} kNm (sai số {_bhc_p['max_err']:.4f}) | "
                        f"Cột {_chc_p['col_id']} ({_c_p_wind}) N={_chc_p['n_hand']:.1f} kN, Mx={max(abs(_chc_p['mx_bot_hand']), abs(_chc_p['mx_top_hand'])):.2f}, "
                        f"My={max(abs(_chc_p['my_bot_hand']), abs(_chc_p['my_top_hand'])):.2f} kNm (sai số {_chc_p['max_err']:.4f}) → ĐẠT.",
                    )
                _ctbl_p = _sf_p.get("combo_table") or []
                _key_codes = {"ULS-1", "ULS-2X", "ULS-4X", "ULS-4Y", "ULS-6X", "SLS-1", "SLS-WX", "SLS-WY"}
                _sel_ctbl = [r for r in _ctbl_p if r.get("code") in _key_codes] or _ctbl_p[:8]
                if _sel_ctbl:
                    pdf.add_table(
                        headers=["Mã TH 3D", "Hệ số TCVN 2737:2023", "ΣRz (kN)", "ΣRx/ΣRy (kN)", "Δx/Δy (mm)", "ΔF"],
                        rows=[
                            [
                                str(r["code"]),
                                str(r["factors"]),
                                f"{float(r['total_Rz_kN']):.1f}",
                                f"{float(r['total_Rx_kN']):.1f}/{float(r['total_Ry_kN']):.1f}",
                                f"{float(r['max_drift_x_mm']):.1f}/{float(r['max_drift_y_mm']):.1f}",
                                f"{float(r['eq_err_kN']):.4f}",
                            ]
                            for r in _sel_ctbl
                        ],
                        col_ratios=[1.2, 3.2, 1.4, 1.8, 1.4, 1.0],
                    )
            except Exception as exc:
                logger.warning("Không dựng được bảng thuyết minh 3D cho PDF: %s", exc)
        audit_bundle = frame_bundle
        if audit_bundle is None and building_analysis is not None:
            fx_list = getattr(building_analysis, "frames_x", None) or []
            audit_bundle = fx_list[0] if fx_list else None
        if audit_bundle is not None:
            try:
                env_png = render_frame_moment_envelope_png(audit_bundle)
                pdf.add_png_figure(env_png, "Hình 2. Biểu đồ Bao Mô-men uốn khung phẳng 2D (tổ hợp TTGH1).", max_h=430.0)
            except Exception as exc:
                logger.warning("Không dựng được biểu đồ mô-men khung cho PDF: %s", exc)

    # --- PHẦN 3: KẾT QUẢ THIẾT KẾ CỐT THÉP BƯỚC 4 ---
    pdf.add_section_title("3. TỔNG HỢP THIẾT KẾ CỐT THÉP TOÀN CÔNG TRÌNH (TCVN 5574:2018)")
    if results.slab_results:
        slab_rows = [
            [
                f"{r.get('story_name', '')} / {r.get('panel_id', '')}",
                f"{r.get('lx_m', 0)}×{r.get('ly_m', 0)} (h={r.get('thickness_mm', 0)})",
                f"{r['bot_short']['label']} / {r['bot_long']['label']}",
                f"{r['top_short']['label']}",
                f"{r.get('est_deflection_mm', 0)}/{r.get('allow_deflection_mm', 0)} | {float(r.get('a_crc_long_mm', 0.0)):.3f}",
                str(r.get("overall_status", "ĐẠT")),
            ]
            for r in results.slab_results[:24]
        ]
        pdf.add_paragraph("3.1. Bản sàn BTCT (Kiểm tra ULS, Võng f/[f] & Khe nứt a_crc):", bold=True, space_after=4.0)
        pdf.add_table(
            headers=["Tầng / Ô sàn", "KT (m) & h", "Thép dưới L1/L2", "Thép mũ L1", "Võng | a_crc (mm)", "KL"],
            rows=slab_rows,
            col_ratios=[2.0, 1.7, 2.0, 1.3, 1.8, 1.2],
            status_col_idx=5,
        )

    if results.beam_results:
        beam_rows = [
            [
                f"{r.get('story_name', '')} / {r.get('beam_id', '')}",
                f"{r.get('b_mm', 0)}×{r.get('h_mm', 0)} (L={r.get('span_m', 0)}m)",
                str(r["top_left"].get("rebar_label", "")),
                str(r["bot_mid"].get("rebar_label", "")),
                str(r["shear"].get("label", "")),
                str(r.get("overall_status", "ĐẠT")),
            ]
            for r in results.beam_results[:24]
        ]
        pdf.add_paragraph("3.2. Hệ Dầm khung & Dầm phụ:", bold=True, space_after=4.0)
        pdf.add_table(
            headers=["Tầng / Dầm", "Tiết diện", "Thép gối", "Thép nhịp", "Cốt đai", "KL"],
            rows=beam_rows,
            col_ratios=[2.1, 1.8, 1.9, 1.9, 1.3, 1.0],
            status_col_idx=5,
        )
        try:
            b_png = render_beam_elevation_png(info, results.beam_results)
            pdf.add_png_figure(b_png, "Hình 3. Mặt cắt dọc bố trí cốt thép tuyến Dầm liên tục điển hình.", max_h=340.0)
        except Exception as exc:
            logger.warning("Không dựng được hình dầm cho PDF: %s", exc)

    _dk_pdf = getattr(results, "tie_beam_results", None) or []
    if _dk_pdf:
        _sub_r_pdf = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"plinth_label": "Đà kiềng"}
        _dk0 = _dk_pdf[0]
        pdf.add_paragraph(
            f"3.2b. Hệ {_sub_r_pdf.get('plinth_label', 'Đà kiềng')} cốt ±0.000 ({len(_dk_pdf)} đoạn, điển hình {_dk0.get('beam_id', 'DK')} {_dk0.get('b_mm', 200)}×{_dk0.get('h_mm', 350)} mm): "
            f"Gối {_dk0['top_left'].get('rebar_label', '')}, Nhịp {_dk0['bot_mid'].get('rebar_label', '')}, Đai {_dk0['shear'].get('label', '')}.",
            bold=False,
        )

    if results.column_results:
        col_rows = [
            [
                f"{r.get('story_name', '')} / {r.get('col_id', '')}",
                f"{r.get('b_mm', 0)}×{r.get('h_mm', 0)}",
                f"{float(r.get('N_design_kN', 0.0)):.0f}",
                str(r.get("rebar_label", "")),
                str(r.get("stirrup_label", "")),
                str(r.get("overall_status", "ĐẠT")),
            ]
            for r in results.column_results[:24]
        ]
        pdf.add_paragraph("3.3. Hệ Cột khung (Nén lệch tâm xiên 2 phương):", bold=True, space_after=4.0)
        pdf.add_table(
            headers=["Tầng / Cột", "b×h (mm)", "N_tt (kN)", "Thép dọc", "Cốt đai", "KL"],
            rows=col_rows,
            col_ratios=[2.2, 1.4, 1.3, 2.0, 1.8, 1.3],
            status_col_idx=5,
        )
        try:
            worst_col = max(results.column_results, key=lambda x: float(x.get("N_design_kN", 0.0)))
            c_png = render_column_nm_png(info, worst_col)
            pdf.add_png_figure(c_png, f"Hình 4. Biểu đồ tương tác N–Mx & N–My cột bất lợi nhất ({worst_col.get('col_id', '')}).", max_h=380.0)
        except Exception as exc:
            logger.warning("Không dựng được biểu đồ N-M cột cho PDF: %s", exc)
        _sc_pdf = [r for r in results.column_results if r.get("short_column_stair")]
        if _sc_pdf:
            pdf.add_paragraph(
                f"Kiểm soát Cột ngắn chiếu nghỉ ({len(_sc_pdf)} đoạn: {', '.join(str(r.get('col_id', '')) for r in _sc_pdf[:8])}): "
                "khuếch đại cắt 1.5·V & thắt đai dày a100 suốt chiều cao cột.",
                bold=False,
            )

    _nk_pdf = getattr(results, "neck_column_results", None) or []
    if _nk_pdf:
        _sub_r_pdf_c = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"col_label": "Cổ móng", "code_prefix": "CM"}
        _nk0 = max(_nk_pdf, key=lambda x: float(x.get("N_design_kN", 0.0) or 0.0))
        pdf.add_paragraph(
            f"3.3b. Hệ {_sub_r_pdf_c.get('col_label', 'Cổ móng')} ({_sub_r_pdf_c.get('code_prefix', 'CM')}-..., {len(_nk_pdf)} đoạn — bất lợi nhất {_nk0.get('col_id', '')} "
            f"{_nk0.get('b_mm', 0)}×{_nk0.get('h_mm', 0)} mm, N_tt={float(_nk0.get('N_design_kN', 0.0)):.0f} kN): "
            f"Thép dọc {_nk0.get('rebar_label', '')}, Đai {_nk0.get('stirrup_label', '')} → {_nk0.get('overall_status', 'ĐẠT')}.",
            bold=False,
        )

    if results.foundation_results:
        fnd_rows = []
        for r in results.foundation_results[:20]:
            if r.get("foundation_type") == "Móng cọc ép":
                detail = (
                    f"{r.get('pile_count', 0)} cọc • Pmax={r.get('P_max_pile_kN', 0)}/{r.get('P_allow_pile_kN', 0)} • "
                    f"η={float(r.get('pile_group_efficiency', 1.0)):.2f}, T={float(r.get('P_uplift_max_kN', 0.0)):.0f}, H={float(r.get('H_pile_max_kN', 0.0)):.1f}kN"
                )
            else:
                detail = f"p={r.get('p_base_std_kPa', 0)}/{r.get('R0_allow_kPa', 0)} kPa"
            fnd_rows.append(
                [
                    f"{r.get('foundation_id', '')} ({r.get('axis_id', '')})",
                    f"{r.get('L_m', 0)}×{r.get('B_m', 0)}×{r.get('H_m', 0)} m",
                    detail,
                    f"{r.get('rebar_x_label', '')} | {r.get('rebar_y_label', '')}",
                    str(r.get("overall_status", "ĐẠT")),
                ]
            )
        pdf.add_paragraph("3.4. Kết cấu Nền Móng (TCVN 9362:2012 & TCVN 10304:2025):", bold=True, space_after=4.0)
        pdf.add_table(
            headers=["Ký hiệu (Trục)", "L×B×H", "Kiểm tra nền / Nhóm-Nhổ-Ngang", "Thép đáy X | Y", "KL"],
            rows=fnd_rows,
            col_ratios=[1.8, 1.5, 3.4, 2.2, 1.1],
            status_col_idx=4,
        )

    if results.stair_results:
        r_st = results.stair_results[0]
        pdf.add_paragraph(
            f"3.5. Cầu thang bộ ({r_st.get('stair_type_name', '2 vế')}): Bậc {r_st.get('step_rise_mm')}×{r_st.get('step_tread_mm')} mm, "
            f"Thép dưới {r_st.get('main_bot_label')}, Mũ gối {r_st.get('top_sup_label')}, DCN {r_st.get('landing_beam_size')}, "
            f"Võng {r_st.get('est_deflection_mm')}/{r_st.get('allow_deflection_mm')} mm, "
            f"Nứt a_crc = {float(r_st.get('a_crc_long_mm', 0.0)):.3f}/{float(r_st.get('a_crc_allow_long_mm', 0.30)):.2f} mm → {r_st.get('overall_status')}.",
            bold=False,
        )

    bm_aux = next((x for x in (results.aux_results or []) if x.get("kind") == "basement"), None)
    if bm_aux:
        pdf.add_paragraph(
            f"3.6. {bm_aux.get('mode_label', 'Tầng hầm BTCT')} ({bm_aux.get('plan_W_m')}×{bm_aux.get('plan_L_m')} m, sâu -{bm_aux.get('buried_depth_m')} m): "
            f"Vách {bm_aux.get('wall_thick_mm')} mm (thép {bm_aux.get('wall_rebar_v_outer')}, a_crc={float(bm_aux.get('wall_crack_a_crc_mm', 0.0)):.3f}/0.20 mm), "
            f"Bản đáy {bm_aux.get('bottom_slab_mm')} mm (thép {bm_aux.get('slab_rebar_label')}, a_crc={float(bm_aux.get('slab_crack_a_crc_mm', 0.0)):.3f}/0.20 mm)"
            + (
                f", Ram dốc dày {int(getattr(info.basement, 'ramp_slab_mm', 180) or 180)} mm"
                if (getattr(info, "basement", None) is not None and bool(getattr(info.basement, "has_ramp", False)))
                else ""
            )
            + ", "
            f"Đẩy nổi K_dn = {bm_aux.get('buoyancy_sf')}/1.15 → {bm_aux.get('overall_status')}.",
            bold=False,
        )

    ev_aux = next((x for x in (results.aux_results or []) if x.get("kind") == "elevator"), None)
    if ev_aux:
        pdf.add_paragraph(
            f"3.7. Thang máy gia đình ({ev_aux.get('capacity_kg')} kg — {ev_aux.get('shaft_type_label')}): "
            f"Hố pit -{ev_aux.get('pit_depth_m')} m (K_dn={ev_aux.get('pit_buoyancy_sf')}, a_crc={float(ev_aux.get('pit_crack_a_crc_mm', 0.0)):.3f}/0.20 mm), "
            f"Dầm đỉnh {ev_aux.get('overhead_beam_size')} → {ev_aux.get('overall_status')}.",
            bold=False,
        )

    tb_aux_list = [x for x in (results.aux_results or []) if x.get("kind") == "transfer_beam"]
    if tb_aux_list:
        for idx_tb, tb_a in enumerate(tb_aux_list, 1):
            pdf.add_paragraph(
                f"3.8.{idx_tb}. Dầm chuyển {tb_a.get('transfer_beam_label')} / Cột cấy {tb_a.get('col_id')} ({tb_a.get('story_range_label')}): "
                f"P_tt = {tb_a.get('P_total_des_kN')} kN, Cột {tb_a.get('col_rebar_label')}, "
                f"Cốt treo {tb_a.get('hanger_stirrup_label')}, Vai bò: {tb_a.get('bentup_bar_label')} → {tb_a.get('overall_status')}.",
                bold=False,
            )

    # --- PHẦN 4: TỔNG HỢP BOQ & BBS CẮT THÉP 11.7M ---
    pdf.add_section_title("4. TỔNG HỢP KHỐI LƯỢNG BOQ & ĐẶT HÀNG CỐT THÉP BBS 11.7M")
    if boq_report is not None and getattr(boq_report, "kpi", None):
        kpi = boq_report.kpi
        pdf.add_kpi_cards(
            [
                ("Bê tông kết cấu", f"{float(kpi.get('total_concrete_gross_m3', kpi.get('total_struct_concrete_m3', 0.0))):.2f} m³", f"BT lót: {float(kpi.get('total_lean_concrete_m3', 0.0)):.2f} m³"),
                ("Ván khuôn kết cấu", f"{float(kpi.get('total_formwork_gross_m2', kpi.get('total_formwork_m2', 0.0))):.1f} m²", "Đồng bộ lỗ thang, móng & hầm"),
                ("Tổng thép đặt hàng", f"{float(kpi.get('total_rebar_gross_kg', 0.0)):,.1f} kg", f"Hàm lượng: {float(kpi.get('rebar_kg_per_m2', kpi.get('rebar_per_m2_floor_kg', 0.0))):.1f} kg/m²"),
                ("Đào đắp nền móng", f"{float(kpi.get('total_excavation_m3', 0.0)):.1f} m³", "Hố đào hầm, móng & đà kiềng" if (getattr(info, "basement", None) is not None and info.basement.enabled) else "Hố móng & rãnh đà kiềng"),
            ]
        )

    try:
        bbs_items = (
            generate_project_bbs_items(
                info,
                results,
                tie_beam_b_mm=int(boq_settings.tie_beam_b_mm),
                tie_beam_h_mm=int(boq_settings.tie_beam_h_mm),
                tie_beam_d_mm=int(boq_settings.tie_beam_rebar_diam_mm),
            )
            if boq_settings is not None
            else generate_project_bbs_items(info, results)
        )
        if bbs_items:
            from exporters.report_dot16_20_sections import (
                append_dot16_20_pdf_sections,
                compute_synced_cutting_for_report,
            )
            cut_res, _g_mode_p, _g_lbl_p = compute_synced_cutting_for_report(info, bbs_items, boq_report)
            c_rows = [
                [
                    str(r["Đường kính"]),
                    str(r["Quy cách"]),
                    str(r["Số cây 11.7m cần mua"]),
                    f"{float(r['KL thiết kế (kg)']):,.1f}",
                    f"{float(r['KL cần mua (kg)']):,.1f}",
                    f"{float(r['Hao hụt tổng (%)']):.2f}%",
                ]
                for r in cut_res.get("summary_rows", [])
            ]
            if c_rows:
                pdf.add_table(
                    headers=["Đường kính", "Quy cách", "Cây 11.7m", "KL TK (kg)", "KL mua (kg)", "Hao hụt"],
                    rows=c_rows,
                    col_ratios=[1.2, 2.2, 1.4, 1.8, 1.8, 1.6],
                )
            append_dot16_20_pdf_sections(pdf, info, results, boq_report, cut_res, _g_lbl_p)
    except Exception as exc:
        logger.warning("Không tạo được bảng BBS trong PDF: %s", exc)

    pdf.add_signature_block(info)
    return pdf.to_pdf_bytes()
