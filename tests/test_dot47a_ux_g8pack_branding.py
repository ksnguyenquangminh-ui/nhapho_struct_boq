"""Kiểm thử Đợt 47A — Gỡ khóa stDataEditor, Xuất/Nhập .g8price & Thương hiệu/Logo trên Hồ sơ Word."""

from __future__ import annotations

import io
from dataclasses import asdict
from pathlib import Path

from docx import Document
from PIL import Image

from core.quote_g8_engine import (
    get_factory_g8_base_prices,
    load_default_contractor_branding,
    parse_g8_price_pack_bytes,
    reset_default_contractor_branding,
    save_default_contractor_branding,
    serialize_g8_price_pack_bytes,
)
from core.quote_norms_engine import generate_floor_detailed_new_build_items
from core.site_management import resolve_effective_site_profile
from exporters.site_contract_word_exporter import export_construction_contract_word_bytes
from exporters.site_docs_exporter import (
    export_acceptance_dossier_word_bytes,
    export_quotation_word_bytes,
)
from exporters.word_branding import encode_logo_image_to_b64, resolve_effective_branding
from models.geometry_model import BuildingGeometry
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from models.site_management_model import ContractorBrandingConfig
from utils.project_io import load_project_from_bytes, serialize_project_bytes

REPO_ROOT = Path(__file__).resolve().parent.parent


def _make_sample_png_bytes() -> bytes:
    img = Image.new("RGBA", (640, 240), (30, 58, 95, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _docx_full_text(raw_bytes: bytes) -> str:
    doc = Document(io.BytesIO(raw_bytes))
    parts = [p.text for p in doc.paragraphs]
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                parts.append(cell.text)
    for sec in doc.sections:
        parts.extend(p.text for p in sec.header.paragraphs)
        parts.extend(p.text for p in sec.footer.paragraphs)
    return "\n".join(parts)


def test_dot47a_sidebar_does_not_shield_st_data_editor():
    """Lớp phủ click-guard chỉ khóa biểu đồ/bảng đọc, KHÔNG bọc stDataEditor để người dùng sửa trực tiếp như Excel."""
    sb_src = (REPO_ROOT / "ui/components/viewport_scroll.py").read_text(encoding="utf-8")
    idx_start = sb_src.index("var TARGET_SELECTOR = [")
    idx_end = sb_src.index("].join(', ');", idx_start)
    selector_block = sb_src[idx_start:idx_end]
    assert "stDataEditor" not in selector_block
    assert "stPlotlyChart" in selector_block
    assert "function isEditableGrid(el)" in sb_src


def test_dot47a_g8price_pack_roundtrip_and_branding_defaults(tmp_path):
    """Xuất/Nhập tệp .g8price bảo toàn giá gốc, định mức tùy chỉnh và thương hiệu công ty (kèm logo)."""
    logo_b64 = encode_logo_image_to_b64(_make_sample_png_bytes(), max_width_px=320)
    assert len(logo_b64) > 100

    br = ContractorBrandingConfig(
        company_name="CÔNG TY TNHH XÂY DỰNG MINH ANH",
        tagline="Thiết kế & Thi công Nhà phố Trọn gói",
        phone="0909 888 777",
        bank_account="STK 19008888 — VCB TP.HCM",
        footer_text="Minh bạch vật tư – Bền vững kết cấu",
        default_quote_terms="Báo giá có hiệu lực 15 ngày kể từ ngày phát hành.",
        warranty_terms="Bảo hành kết cấu 05 năm, hoàn thiện 12 tháng.",
        logo_filename="logo_minh_anh.png",
        logo_b64=logo_b64,
    )
    prices = get_factory_g8_base_prices()
    first_code = next(iter(prices.keys()))
    prices[first_code] = 123_456.0

    pack_bytes = serialize_g8_price_pack_bytes(
        prices,
        custom_norms={"AE.22223": [{"res_code": "VL-01", "res_type": "Vật tư", "name": "Test", "unit": "viên", "norm_qty": 68.0}]},
        branding_dict=asdict(br),
    )
    parsed = parse_g8_price_pack_bytes(pack_bytes)
    assert parsed["base_prices"][first_code] == 123_456.0
    assert parsed["custom_norms"]["AE.22223"][0]["norm_qty"] == 68.0
    assert parsed["branding"]["company_name"] == "CÔNG TY TNHH XÂY DỰNG MINH ANH"
    assert parsed["branding"]["logo_b64"] == logo_b64

    br_file = tmp_path / "default_contractor_branding.json"
    save_default_contractor_branding(asdict(br), store_path=br_file)
    loaded_d, ts = load_default_contractor_branding(store_path=br_file)
    assert ts != "" and loaded_d["phone"] == "0909 888 777"
    eff = resolve_effective_branding(None, store_path=br_file)
    assert eff.company_name == "CÔNG TY TNHH XÂY DỰNG MINH ANH"
    reset_default_contractor_branding(store_path=br_file)
    assert not br_file.exists()


def test_dot47a_word_exports_embed_logo_branding_terms_and_boq_roundtrip():
    """File Word Báo giá, Hợp đồng & Nghiệm thu tự chèn Logo (inline_shape), Letterhead, Footer và Điều khoản."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    sm = info.site_management
    sm.mode = "standalone"
    pf = resolve_effective_site_profile(info)
    sm.quote_items = generate_floor_detailed_new_build_items(info, None, pf)
    sm.branding = ContractorBrandingConfig(
        show_branding_on_word=True,
        company_name="CÔNG TY XÂY DỰNG ĐỈNH CAO",
        tagline="Chuyên gia Nhà phố TCVN",
        address="123 Lê Lợi, Q.1, TP.HCM",
        phone="0901 234 567",
        email="info@dinhcao.vn",
        tax_code="0312345678",
        bank_account="STK 88889999 — ACB TP.HCM",
        footer_text="Chất lượng tạo uy tín",
        default_quote_terms="Đơn giá áp dụng cho công trình hẻm > 4m.",
        warranty_terms="Bảo hành kết cấu 5 năm theo hợp đồng.",
        logo_filename="logo.png",
        logo_b64=encode_logo_image_to_b64(_make_sample_png_bytes()),
    )

    raw_boq = serialize_project_bytes(info, BuildingGeometry(), ProjectResults())
    reloaded, _, _ = load_project_from_bytes(raw_boq)
    assert reloaded.site_management.branding.company_name == "CÔNG TY XÂY DỰNG ĐỈNH CAO"
    assert len(reloaded.site_management.branding.logo_b64) > 100

    q_bytes = export_quotation_word_bytes(reloaded)
    q_doc = Document(io.BytesIO(q_bytes))
    assert len(q_doc.inline_shapes) >= 1
    q_txt = _docx_full_text(q_bytes)
    for tok in (
        "CÔNG TY XÂY DỰNG ĐỈNH CAO",
        "0901 234 567",
        "Chất lượng tạo uy tín",
        "ĐIỀU KHOẢN BÁO GIÁ, CAM KẾT BẢO HÀNH",
        "STK 88889999 — ACB TP.HCM",
        "Bảo hành kết cấu 5 năm",
    ):
        assert tok in q_txt, f"Thiếu '{tok}' trong Word Báo giá"

    ct_doc = Document(io.BytesIO(export_construction_contract_word_bytes(reloaded)))
    acc_doc = Document(io.BytesIO(export_acceptance_dossier_word_bytes(reloaded)))
    assert len(ct_doc.inline_shapes) >= 1
    assert len(acc_doc.inline_shapes) >= 1
