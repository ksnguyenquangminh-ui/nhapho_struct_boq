"""Tiện ích cá nhân hóa Thương hiệu Nhà thầu trên hồ sơ Word (.docx): Logo, Letterhead, Header/Footer & Điều khoản Báo giá."""

from __future__ import annotations

import base64
import io
import logging
from typing import Any, Optional

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from PIL import Image

from core.quote_g8_engine import load_default_contractor_branding
from exporters.word_report_primitives import _add_paragraph, _set_run_font
from models.site_management_model import ContractorBrandingConfig, SiteManagementData

logger = logging.getLogger(__name__)


def encode_logo_image_to_b64(raw_bytes: bytes, max_width_px: int = 480) -> str:
    """Chuẩn hóa và thu gọn ảnh logo (PNG/JPG/WEBP) về PNG tối đa `max_width_px` rồi mã hóa Base64."""
    img = Image.open(io.BytesIO(raw_bytes))
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGBA")
    if img.width > max_width_px and img.width > 0:
        ratio = max_width_px / float(img.width)
        new_h = max(1, int(round(img.height * ratio)))
        img = img.resize((max_width_px, new_h), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def resolve_effective_branding(
    sm: Optional[SiteManagementData],
    store_path: Any = None,
) -> ContractorBrandingConfig:
    """Hợp nhất thương hiệu hiệu lực: ưu tiên cấu hình riêng của dự án, tự kế thừa mặc định công ty cho trường còn trống."""
    proj_b = getattr(sm, "branding", None) if sm is not None else None
    if not isinstance(proj_b, ContractorBrandingConfig):
        proj_b = ContractorBrandingConfig()

    def_dict, _ = load_default_contractor_branding(store_path=store_path)
    if not def_dict:
        return proj_b

    def_b = ContractorBrandingConfig.from_dict(def_dict)
    if not proj_b.has_custom_content():
        return ContractorBrandingConfig(
            show_branding_on_word=proj_b.show_branding_on_word and def_b.show_branding_on_word,
            company_name=def_b.company_name,
            tagline=def_b.tagline,
            address=def_b.address,
            phone=def_b.phone,
            email=def_b.email,
            tax_code=def_b.tax_code,
            bank_account=def_b.bank_account,
            footer_text=def_b.footer_text,
            default_quote_terms=def_b.default_quote_terms,
            warranty_terms=def_b.warranty_terms,
            logo_filename=def_b.logo_filename,
            logo_b64=def_b.logo_b64,
        )

    return ContractorBrandingConfig(
        show_branding_on_word=proj_b.show_branding_on_word,
        company_name=proj_b.company_name or def_b.company_name,
        tagline=proj_b.tagline or def_b.tagline,
        address=proj_b.address or def_b.address,
        phone=proj_b.phone or def_b.phone,
        email=proj_b.email or def_b.email,
        tax_code=proj_b.tax_code or def_b.tax_code,
        bank_account=proj_b.bank_account or def_b.bank_account,
        footer_text=proj_b.footer_text or def_b.footer_text,
        default_quote_terms=proj_b.default_quote_terms or def_b.default_quote_terms,
        warranty_terms=proj_b.warranty_terms or def_b.warranty_terms,
        logo_filename=proj_b.logo_filename or def_b.logo_filename,
        logo_b64=proj_b.logo_b64 or def_b.logo_b64,
    )


def _set_table_borders_letterhead(tbl: Any) -> None:
    """Ẩn viền trên/trái/phải/trong, chỉ giữ 1 đường gạch chân xanh navy mảnh phía dưới khối Letterhead."""
    tbl_pr = tbl._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "none")
        borders.append(el)
    bot = OxmlElement("w:bottom")
    bot.set(qn("w:val"), "single")
    bot.set(qn("w:sz"), "8")
    bot.set(qn("w:space"), "0")
    bot.set(qn("w:color"), "1E3A5F")
    borders.append(bot)
    tbl_pr.append(borders)


def apply_word_branding_header_footer(
    doc: Document,
    branding: ContractorBrandingConfig,
    fallback_company_name: str = "",
) -> bool:
    """
    Chèn khối Letterhead (Logo + thông tin công ty) ở đầu tài liệu Word và cấu hình Header/Footer cho toàn bộ các trang.
    Trả về True nếu có chèn nội dung thương hiệu.
    """
    if not branding or not branding.show_branding_on_word or not branding.has_custom_content():
        return False

    comp_name = (branding.company_name or fallback_company_name or "").strip()
    logo_bytes: Optional[bytes] = None
    if branding.logo_b64:
        try:
            logo_bytes = base64.b64decode(branding.logo_b64)
        except Exception as exc:
            logger.warning("Không giải mã được logo_b64 khi xuất Word: %s", exc)
            logo_bytes = None

    # 1. Khối Letterhead đầu trang 1
    if logo_bytes or comp_name or branding.address or branding.phone or branding.email:
        ncols = 2 if logo_bytes else 1
        tbl = doc.add_table(rows=1, cols=ncols)
        tbl.autofit = True
        _set_table_borders_letterhead(tbl)

        info_cell = tbl.cell(0, 1) if logo_bytes else tbl.cell(0, 0)
        if logo_bytes:
            logo_cell = tbl.cell(0, 0)
            logo_cell.width = Cm(3.2)
            p_img = logo_cell.paragraphs[0]
            p_img.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p_img.paragraph_format.space_before = Pt(0)
            p_img.paragraph_format.space_after = Pt(3)
            try:
                p_img.add_run().add_picture(io.BytesIO(logo_bytes), width=Cm(2.7))
            except Exception as exc:
                logger.warning("Không thể chèn ảnh logo vào file Word: %s", exc)

        p_info = info_cell.paragraphs[0]
        p_info.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p_info.paragraph_format.space_before = Pt(0)
        p_info.paragraph_format.space_after = Pt(4)
        if comp_name:
            r_name = p_info.add_run(comp_name.upper())
            _set_run_font(r_name, size_pt=11.0, bold=True, color=RGBColor(0x1E, 0x3A, 0x5F))
        if branding.tagline:
            r_tag = p_info.add_run(f"\n{branding.tagline}")
            _set_run_font(r_tag, size_pt=9.0, italic=True, color=RGBColor(0x33, 0x41, 0x55))
        meta_lines = []
        if branding.address:
            meta_lines.append(f"Đ/c: {branding.address}")
        contact_parts = []
        if branding.phone:
            contact_parts.append(f"Hotline: {branding.phone}")
        if branding.email:
            contact_parts.append(f"Email: {branding.email}")
        if branding.tax_code:
            contact_parts.append(f"MST: {branding.tax_code}")
        if contact_parts:
            meta_lines.append(" | ".join(contact_parts))
        if meta_lines:
            r_meta = p_info.add_run("\n" + "\n".join(meta_lines))
            _set_run_font(r_meta, size_pt=8.5, color=RGBColor(0x47, 0x55, 0x69))

        spacer = doc.add_paragraph()
        spacer.paragraph_format.space_before = Pt(0)
        spacer.paragraph_format.space_after = Pt(4)

    # 2. Header & Footer cho mọi section
    hdr_parts = [x for x in (comp_name, branding.phone, branding.email) if x]
    hdr_text = "  •  ".join(hdr_parts)
    ftr_parts = [x for x in (branding.footer_text.strip(), f"TK: {branding.bank_account.strip()}" if branding.bank_account.strip() else "") if x]
    ftr_text = "  |  ".join(ftr_parts) or comp_name

    for sec in doc.sections:
        if hdr_text:
            hp = sec.header.paragraphs[0]
            hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            hr = hp.add_run(hdr_text)
            _set_run_font(hr, size_pt=8.0, italic=True, color=RGBColor(0x64, 0x74, 0x8B))
        if ftr_text:
            fp = sec.footer.paragraphs[0]
            fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            fr = fp.add_run(ftr_text)
            _set_run_font(fr, size_pt=8.0, italic=True, color=RGBColor(0x64, 0x74, 0x8B))

    return True


def append_quote_terms_block(
    doc: Document,
    branding: ContractorBrandingConfig,
) -> bool:
    """Chèn mục Điều khoản phạm vi công việc, Bảo hành & Thông tin thanh toán vào cuối Báo giá Word nếu đã khai báo."""
    if not branding or not branding.show_branding_on_word:
        return False
    has_any = any(
        str(getattr(branding, k, "") or "").strip()
        for k in ("default_quote_terms", "warranty_terms", "bank_account")
    )
    if not has_any:
        return False

    _add_paragraph(
        doc,
        "ĐIỀU KHOẢN BÁO GIÁ, CAM KẾT BẢO HÀNH & THÔNG TIN THANH TOÁN",
        size_pt=10.2,
        bold=True,
        space_before=8,
        space_after=3,
    )
    if branding.default_quote_terms.strip():
        _add_paragraph(doc, f"1. Phạm vi & điều kiện áp dụng:\n{branding.default_quote_terms.strip()}", size_pt=8.8, space_after=3)
    if branding.warranty_terms.strip():
        _add_paragraph(doc, f"2. Chính sách bảo hành công trình:\n{branding.warranty_terms.strip()}", size_pt=8.8, space_after=3)
    if branding.bank_account.strip():
        _add_paragraph(doc, f"3. Thông tin tài khoản thanh toán: {branding.bank_account.strip()}", size_pt=8.8, bold=True, space_after=4)
    return True
