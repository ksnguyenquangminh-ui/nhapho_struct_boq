"""Kiểm thử Đợt 21: Minh bạch Hợp đồng (Địa chỉ/SĐT/Đối chiếu tiền), formula_note BBS, Hợp nhất Strap Beam, Word/PDF Đợt 16-18 & Xả RAM Cloud."""

import io

from docx import Document

from core.boq import BOQSettings
from core.boq.grouping_and_sync import build_synchronized_boq_bundle
from core.design.beam_design import design_beam
from core.design.column_design import design_column
from core.design.structural_optimization_suite import design_boundary_strap_beam
from core.site_management import generate_rough_quote_items, resolve_effective_site_profile
from exporters.pdf_report_exporter import export_report_to_pdf_bytes
from exporters.site_contract_word_exporter import export_construction_contract_word_bytes
from exporters.word_report_exporter import export_report_to_word_bytes
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.components.model_3d_viewer import build_building_3d_model_with_catalog, build_interactive_3d_html
from utils.perf_cache import evict_heavy_export_caches


def test_dot21_contract_address_phone_and_price_reconciliation():
    """Hợp đồng Word lưu đủ Địa chỉ/SĐT riêng 2 bên qua JSON & ghi rõ đối chiếu Điều 4.1 vs Phụ lục 01."""
    info = ProjectInfo()
    info.site_management.mode = "standalone"
    ct = info.site_management.contract
    ct.party_a_name = "Ông Lê Văn B"
    ct.party_a_address = "123 Lê Trọng Tấn, Tân Phú, TP.HCM"
    ct.party_a_phone = "0909123456"
    ct.party_b_address = "45 Tân Kỳ Tân Quý, Tân Phú, TP.HCM"
    ct.party_b_phone = "0918654321"
    ct.original_value_vnd = 1_500_000_000.0

    pf = resolve_effective_site_profile(info)
    info.site_management.quote_items = generate_rough_quote_items(info, None, pf, default_multiplier=1.0)

    reloaded = ProjectInfo.from_dict(info.to_dict())
    assert reloaded.site_management.contract.party_a_address == "123 Lê Trọng Tấn, Tân Phú, TP.HCM"
    assert reloaded.site_management.contract.party_b_phone == "0918654321"

    b_doc = export_construction_contract_word_bytes(reloaded)
    doc = Document(io.BytesIO(b_doc))
    txt = "\n".join(p.text for p in doc.paragraphs)
    for t in doc.tables:
        for row in t.rows:
            txt += "\n" + " | ".join(c.text for c in row.cells)

    assert "123 Lê Trọng Tấn" in txt
    assert "0909123456" in txt and "0918654321" in txt
    assert "Điều 4.1" in txt and "Phụ lục 01" in txt


def test_dot21_formula_note_transparency_and_word_pdf_dot16_20_sections():
    """Cột formula_note ghi rõ hệ số quy đổi BBS 11.7m; Word & PDF đồng bộ PA2 và nhúng mục Đợt 16-18."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    res = ProjectResults()
    res.beam_results = [
        design_beam("DC-1-T1", "Tầng 1", 4.5, 200, 400, 95.0, 65.0, 95.0, 80.0, "B25", "CB400-V", "CB240-T").to_dict(),
        design_beam("DC-1-T2", "Tầng 2", 4.5, 200, 400, 65.0, 45.0, 65.0, 60.0, "B25", "CB400-V", "CB240-T").to_dict(),
    ]
    res.column_results = [
        design_column("C1-T1", "Tầng 1", 3.8, 220, 300, [(520.0, 25.0)], "B25", "CB400-V").to_dict(),
        design_column("C1-T2", "Tầng 2", 3.4, 220, 300, [(320.0, 18.0)], "B25", "CB400-V").to_dict(),
    ]
    cfg = BOQSettings()
    bundle = build_synchronized_boq_bundle(info, res, cfg, grouping_mode="pa2_by_story", sync_bbs_rebar=True)
    boq_rep = bundle["boq_report"]
    eff_res = bundle["effective_results"]

    # Minh bạch hóa formula_note
    assert any("[Đồng bộ BBS 11.7m (PA2):" in str(it.formula_note) for it in boq_rep.rebar_items)

    # Word & PDF nhúng mục Đợt 16-18 & không lỗi
    w_bytes = export_report_to_word_bytes(info, eff_res, boq_rep, boq_settings=cfg)
    doc = Document(io.BytesIO(w_bytes))
    w_txt = "\n".join(p.text for p in doc.paragraphs)
    assert "5.3. Phương án Gom nhóm" in w_txt
    assert "5.5. Kiểm tra Lực cắt lõi nút khung" in w_txt
    assert bundle["final_sync_signature"] in w_txt

    p_bytes = export_report_to_pdf_bytes(info, eff_res, boq_report=boq_rep, boq_settings=cfg)
    assert len(p_bytes) > 6000


def test_dot21_unified_strap_beam_and_3d_xray_beam_extra():
    """Strap Beam dùng chung 1 lõi duy nhất với QC-07 và 3D X-ray hỗ trợ thanh tăng cường dầm."""
    strap = design_boundary_strap_beam(350.0, 480.0, 4.5, 1.4, 300, 300, 600)
    assert strap["engine"] == "unified_foundation_settlement_eccentric"
    assert strap["M_strap_neg_kNm"] > 0.0 and strap["top_rebar_label"]

    info = ProjectInfo()
    info.ensure_story_layouts()
    fig, catalog = build_building_3d_model_with_catalog(info)
    html = build_interactive_3d_html(fig, catalog)
    assert "hasBeamExtra" in html


def test_dot21_cloud_ram_cache_eviction():
    """evict_heavy_export_caches tự xả bộ đệm nhị phân Bước 6 & Bước 7 khi chuyển bước hoặc mở dự án mới."""
    fake_state = {
        "_p6_export_cache_bundle": {"zip_bytes": b"123"},
        "_p6_export_cache_sig": "abc",
        "_p7_export_cache_bundle": {"zip": b"456"},
        "_p7_export_cache_sig": "def",
        "_p7_ct_word_quick_bytes": b"789",
        "_p7_ct_word_quick_sig": "ghi",
        "boq_report": object(),
    }
    # Rời sang Bước 1 -> xả cả p6 và p7 binary cache, giữ boq_report
    n1 = evict_heavy_export_caches(fake_state, keep_step="1. Thông Số")
    assert n1 == 6
    assert "_p6_export_cache_bundle" not in fake_state
    assert "_p7_export_cache_bundle" not in fake_state
    assert "boq_report" in fake_state

    # Mở dự án mới -> xả toàn bộ
    n2 = evict_heavy_export_caches(fake_state, clear_all_project_caches=True)
    assert n2 >= 1
    assert "boq_report" not in fake_state
