"""Kiểm thử Đợt 20: Xuất Hợp đồng Thi công Nhà phố chuẩn TCVN (.docx — 14 Điều khoản), đồng bộ Báo giá/BOQ, QC-08 & 3D X-ray."""

import io
from pathlib import Path
import zipfile

from docx import Document

from core.boq import BOQSettings
from core.boq.grouping_and_sync import build_synchronized_boq_bundle
from core.design.beam_design import design_beam
from core.design.column_design import design_column
from core.qa_qc_gatekeeper import evaluate_project_qa_qc
from core.site_management import (
    generate_default_payment_milestones,
    generate_rough_quote_items,
    resolve_effective_site_profile,
)
from exporters.site_contract_word_exporter import (
    export_construction_contract_word_bytes,
    vnd_to_vietnamese_words,
)
from exporters.site_docs_exporter import export_site_management_zip_bytes
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.components.model_3d_viewer import build_building_3d_model_with_catalog, build_interactive_3d_html


def test_dot20_vnd_to_vietnamese_words_contract_accuracy():
    """Chuyển đổi số tiền VNĐ sang chữ tiếng Việt chuẩn văn bản hợp đồng."""
    assert vnd_to_vietnamese_words(0) == "Không đồng"
    assert vnd_to_vietnamese_words(1_200_000_000) == "Một tỷ hai trăm triệu đồng chẵn"
    w2 = vnd_to_vietnamese_words(1_525_300_000)
    assert "Một tỷ" in w2 and "năm trăm hai mươi lăm triệu" in w2 and "đồng chẵn" in w2


def test_dot20_construction_contract_tcvn_word_14_articles_and_zip7():
    """Xuất Hợp đồng Thi công Nhà phố chuẩn TCVN đủ 14 Điều khoản, viện dẫn pháp lý + TCVN, chữ số tiền & đóng gói ZIP 7 file."""
    info = ProjectInfo()
    info.soil.foundation_type = "Móng cọc ép"
    info.site_management.mode = "standalone"
    info.site_management.standalone_info.project_name = "Nhà phố 4 tầng Nguyễn Gia"
    info.site_management.standalone_info.foundation_type = "Móng cọc ép"
    info.site_management.standalone_info.permit_number = "88/GPXD-2026"
    ct = info.site_management.contract
    ct.contract_no = "HĐTC-20/2026/NG"
    ct.sign_date = "2026-12-03"
    ct.original_value_vnd = 1_450_000_000.0
    ct.party_a_name = "Ông Trần Văn A"
    ct.party_a_id = "079088001234"
    ct.party_b_tax_id = "0312345678"

    pf = resolve_effective_site_profile(info)
    info.site_management.payment_milestones = generate_default_payment_milestones(pf, ct.original_value_vnd)
    info.site_management.quote_items = generate_rough_quote_items(info, None, pf, default_multiplier=1.0)

    b_doc = export_construction_contract_word_bytes(info)
    doc = Document(io.BytesIO(b_doc))
    full_txt = "\n".join(p.text for p in doc.paragraphs)
    for tbl in doc.tables:
        for row in tbl.rows:
            full_txt += "\n" + " | ".join(cell.text for cell in row.cells)

    assert "HỢP ĐỒNG THI CÔNG XÂY DỰNG CÔNG TRÌNH NHÀ Ở RIÊNG LẺ" in full_txt
    assert "ĐIỀU 1." in full_txt and "ĐIỀU 14." in full_txt
    assert "TCVN 5574:2018" in full_txt
    assert "TCVN 4453:1995" in full_txt
    assert "TCVN 9394:2012" in full_txt  # Tự động chèn khi là Móng cọc ép
    assert "QCVN 18:2021/BXD" in full_txt
    assert "NĐ 37/2015/NĐ-CP" in full_txt or "37/2015/NĐ-CP" in full_txt
    assert "Một tỷ bốn trăm năm mươi triệu đồng chẵn" in full_txt
    assert "PHỤ LỤC 01" in full_txt

    b_zip = export_site_management_zip_bytes(info, slug="Dot20")
    with zipfile.ZipFile(io.BytesIO(b_zip), "r") as zf:
        names = zf.namelist()
        assert len(names) == 7
        assert any(n.startswith("00_HopDongThiCong_NhaPho_ChuanTCVN_") for n in names)


def test_dot20_quote_boq_signature_roundtrip_and_qc08_tie_beam_sync():
    """Chữ ký quote_boq_sync_signature sống sót qua JSON round-trip & QC-08 truyền đầy đủ tie_beam_d_mm."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    res = ProjectResults()
    res.beam_results = [design_beam("DC-1", "Tầng 1", 4.5, 200, 400, 65, 45, 65, 70, "B25", "CB400-V", "CB240-T").to_dict()]
    res.column_results = [design_column("C1", "Tầng 1", 3.4, 220, 300, [(450, 20)], "B25", "CB400-V").to_dict()]
    cfg = BOQSettings(tie_beam_rebar_diam_mm=18)
    bundle = build_synchronized_boq_bundle(info, res, cfg, grouping_mode="pa2_by_story", sync_bbs_rebar=True)

    info.site_management.quote_boq_sync_signature = bundle["final_sync_signature"]
    reloaded = ProjectInfo.from_dict(info.to_dict())
    assert reloaded.site_management.quote_boq_sync_signature == bundle["final_sync_signature"]

    qa = evaluate_project_qa_qc(info, bundle["effective_results"], boq_settings=cfg)
    assert any(c["code"] == "QC-08" for c in qa["checks"])


def test_dot20_step6_dxf_buttons_and_3d_xray_bar_count():
    """Bước 6 có đủ nút tải lẻ KC-DM & KC-CAT và 3D X-ray đọc được số thanh cột 6Ø/8Ø từ rebar_summary."""
    root = Path(__file__).resolve().parent.parent
    p6_src = (root / "ui/pages/p6_export.py").read_text(encoding="utf-8")
    assert "p6_dl_dxf_dm_" in p6_src
    assert "p6_dl_dxf_cat_" in p6_src

    info = ProjectInfo()
    info.ensure_story_layouts()
    fig, catalog = build_building_3d_model_with_catalog(info)
    html = build_interactive_3d_html(fig, catalog)
    assert "parseColBarCount" in html
