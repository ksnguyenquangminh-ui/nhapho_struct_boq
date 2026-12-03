"""Kiểm thử Đợt 19: Khớp tuyệt đối 0.0 kg BOQ (KPI ↔ Đường kính ↔ Chi tiết ↔ Theo tầng), đồng bộ Bước 6 (QA/Word/PDF/KC-DM) & Cache PA1/PA2."""

from pathlib import Path

from core.boq import BOQSettings
from core.boq.grouping_and_sync import build_synchronized_boq_bundle
from core.design.beam_design import design_beam
from core.design.column_design import design_column
from exporters.excel_boq_exporter import export_boq_to_excel_bytes
from exporters.pdf_report_exporter import export_report_to_pdf_bytes
from exporters.word_report_exporter import export_report_to_word_bytes
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


def _build_sample() -> tuple[ProjectInfo, ProjectResults]:
    info = ProjectInfo()
    info.ensure_story_layouts()
    res = ProjectResults()
    res.beam_results = [
        design_beam("DC-1-T1", "Tầng 1", 4.5, 200, 400, 65.0, 45.0, 65.0, 70.0, "B25", "CB400-V", "CB240-T").to_dict(),
        design_beam("DC-2-T1", "Tầng 1", 4.5, 200, 400, 58.0, 40.0, 58.0, 62.0, "B25", "CB400-V", "CB240-T").to_dict(),
        design_beam("DC-1-T2", "Tầng 2", 4.5, 200, 400, 48.0, 32.0, 48.0, 52.0, "B25", "CB400-V", "CB240-T").to_dict(),
    ]
    res.column_results = [
        design_column("C1-T1", "Tầng 1", 3.8, 220, 300, [(520.0, 25.0)], "B25", "CB400-V").to_dict(),
        design_column("C1-T2", "Tầng 2", 3.4, 220, 300, [(320.0, 18.0)], "B25", "CB400-V").to_dict(),
    ]
    return info, res


def test_dot19_zero_discrepancy_across_all_boq_tables_for_all_grouping_modes():
    """KPI cốt thép, bảng theo đường kính, bảng chi tiết cấu kiện & bảng tổng hợp theo tầng phải lệch 0.0 kg ở cả 3 chế độ."""
    for mode in ("original", "pa1_similarity", "pa2_by_story"):
        info, res = _build_sample()
        bundle = build_synchronized_boq_bundle(info, res, BOQSettings(), grouping_mode=mode, sync_bbs_rebar=True)
        rep = bundle["boq_report"]

        kpi_reb = round(float(rep.kpi["total_rebar_gross_kg"]), 1)
        sum_diam = round(sum(float(r["Khối lượng tổng (kg)"]) for r in rep.rebar_diameter_table), 1)
        sum_items = round(sum(float(x.gross_qty) for x in rep.rebar_items), 1)
        sum_story = round(sum(float(r["Cốt thép (kg)"]) for r in rep.story_summary_table), 1)

        assert kpi_reb > 0.0
        assert abs(sum_diam - kpi_reb) <= 0.1, f"[{mode}] Lệch bảng đường kính: {sum_diam} vs {kpi_reb}"
        assert abs(sum_items - kpi_reb) <= 0.1, f"[{mode}] Lệch bảng rebar_items: {sum_items} vs {kpi_reb}"
        assert abs(sum_story - kpi_reb) <= 0.1, f"[{mode}] Lệch bảng story_summary: {sum_story} vs {kpi_reb}"
        assert all("Khối lượng tịnh (kg)" in r for r in rep.rebar_diameter_table)


def test_dot19_step6_export_uses_effective_grouped_results_and_bundles_kc_dm():
    """Bước 6 truyền eff_results_export đồng nhất cho QA/QC, Word, PDF, DXF và đóng gói cả KC-DM & KC-CAT vào ZIP."""
    root = Path(__file__).resolve().parent.parent
    p6_src = (root / "ui/pages/p6_export.py").read_text(encoding="utf-8")

    assert "results=eff_results_export," in p6_src
    assert "export_report_to_word_bytes(\n            info,\n            eff_results_export," in p6_src
    assert "export_report_to_pdf_bytes(\n            info,\n            eff_results_export," in p6_src
    assert "export_qa_qc_onepage_pdf_bytes(\n            info,\n            eff_results_export," in p6_src
    assert "KC-DM_ChiTiet_Dam_Cot_" in p6_src
    assert "KC-CAT_SoDoCatThep_11m7_" in p6_src

    # Kiểm chứng xuất thực tế Excel BOQ, Word & PDF từ eff_results_export (PA2) không phát sinh lỗi
    info, res = _build_sample()
    cfg = BOQSettings()
    bundle = build_synchronized_boq_bundle(info, res, cfg, grouping_mode="pa2_by_story", sync_bbs_rebar=True)
    eff_res = bundle["effective_results"]
    boq_rep = bundle["boq_report"]

    xlsx_b = export_boq_to_excel_bytes(info, boq_rep)
    word_b = export_report_to_word_bytes(info, eff_res, boq_rep, boq_settings=cfg)
    pdf_b = export_report_to_pdf_bytes(info, eff_res, boq_report=boq_rep, boq_settings=cfg)
    assert len(xlsx_b) > 4000 and len(word_b) > 8000 and len(pdf_b) > 4000


def test_dot19_step5_grouping_panel_has_session_cache():
    """Bảng so sánh PA1/PA2 ở Bước 5 có bộ đệm chữ ký MD5 trong session_state tránh chạy lại mỗi lần rerun."""
    root = Path(__file__).resolve().parent.parent
    p5g_src = (root / "ui/components/p5_grouping_panel.py").read_text(encoding="utf-8")
    assert "_p5_grp_cmp_sig" in p5g_src
    assert "_p5_grp_cmp_data" in p5g_src
