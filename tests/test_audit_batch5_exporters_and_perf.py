"""Kiểm thử hồi quy Đợt 5A-5B-5C: Sạch deprecation Streamlit, cache đồ họa, đồng bộ DXF/Word/PDF/PNG & UI/UX."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

from core.analysis.building_analysis import analyze_full_building
from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.boq.boq_aggregator import aggregate_project_boq
from core.design.basement_design import design_basement_system
from core.design.foundation_design import design_isolated_footing
from exporters.dxf_sketch_exporter import export_per_story_dxf_sheets_map, export_sketches_to_dxf_bytes
from exporters.pdf_report_exporter import export_report_to_pdf_bytes
from exporters.report_figures import render_structural_plan_png
from exporters.word_report_exporter import export_report_to_word_bytes
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.components.p4_design_helpers import design_neck_columns_and_tie_beams
from utils.perf_cache import cached_plotly_figure


def _make_full_semi_basement_elevator_project() -> ProjectInfo:
    info = ProjectInfo()
    info.ensure_story_layouts(force_reset=True)
    info.basement.enabled = True
    info.basement.mode = "ban_ham"
    info.basement.clear_height_m = 2.6
    info.basement.buried_depth_m = 1.6
    info.basement.wall_thick_mm = 250
    info.basement.bottom_slab_mm = 300
    info.elevator.enabled = True
    info.elevator.shaft_type = "vach_btct"
    info.stairwell.enabled = True
    return info


def test_batch5a_zero_streamlit_deprecations_and_plotly_cache():
    skip = {"venv", ".venv", ".git", "__pycache__", "_archive_backups", ".pytest_cache"}
    root = Path(__file__).resolve().parent.parent
    bad_ucw = []
    bad_html = []
    for p in root.rglob("*.py"):
        if any(part in skip for part in p.parts) or p.name == "test_audit_batch5_exporters_and_perf.py":
            continue
        txt = p.read_text(encoding="utf-8", errors="ignore")
        if "use_container_width=" in txt:
            bad_ucw.append(str(p))
        if "components.html(" in txt or "components.v1.html(" in txt:
            bad_html.append(str(p))
    assert not bad_ucw, f"Con use_container_width tai: {bad_ucw}"
    assert not bad_html, f"Con components.html tai: {bad_html}"

    calls = {"n": 0}

    def _build():
        calls["n"] += 1
        return {"fig": "ok", "v": calls["n"]}

    r1 = cached_plotly_figure("unit_test_b5", {"a": 1}, _build)
    r2 = cached_plotly_figure("unit_test_b5", {"a": 1}, _build)
    assert r1 == r2
    assert calls["n"] == 1


def test_batch5b_exporters_dxf_word_pdf_png_sync_basement_shortcol_and_vach_btct():
    info = _make_full_semi_basement_elevator_project()
    res2d = analyze_full_building(info, include_wind=False)
    res3d = analyze_full_building_3d(info, res2d_ref=res2d, include_wind=False)
    nk_res, dk_res = design_neck_columns_and_tie_beams(info, res3d, [], psi_val=0.8)

    sample_col = dict(nk_res[0])
    sample_col["col_id"] = "C1-A1"
    sample_col["story_name"] = info.stories[0].name
    sample_col["short_column_stair"] = True
    sample_col["stirrup_label"] = "Ø8a100 (suốt chiều cao — cột ngắn chiếu nghỉ)"

    sample_fnd = design_isolated_footing(foundation_id='M1', axis_id='1-A', N_std_kN=380.0, N_design_kN=450.0, M_design_kNm=25.0, col_b_mm=250, col_h_mm=300, R0_kPa=180.0, Df_m=2.0, concrete_grade='B25', rebar_grade='CB300-V', Mx_design_kNm=25.0, My_design_kNm=12.0, Mx_std_kNm=20.0, My_std_kNm=10.0).to_dict()

    results = ProjectResults(
        column_results=[sample_col],
        neck_column_results=nk_res,
        tie_beam_results=dk_res,
        foundation_results=[sample_fnd],
        aux_results=[design_basement_system(info, full_res=res3d).to_dict()],
    )
    boq = aggregate_project_boq(info, results)

    # 1. DXF tong the + to rieng KC-HAM
    dxf_bytes = export_sketches_to_dxf_bytes(info, results, include_per_story_sheets=False)
    dxf_txt = dxf_bytes.decode("utf-8", errors="ignore")
    assert "H_HAM=" in dxf_txt
    assert "DAM NAP HAM / DA KIENG" in dxf_txt
    assert "SAN NAP HAM +-0.000" in dxf_txt
    assert "LOI VACH BTCT" in dxf_txt
    assert "COT NGAN CHIEU NGHI" in dxf_txt

    sheets = export_per_story_dxf_sheets_map(info, results)
    assert "KC-HAM_TangHam_TuongChan.dxf" in sheets
    ham_txt = sheets["KC-HAM_TangHam_TuongChan.dxf"].decode("utf-8", errors="ignore")
    assert "SAN NAP HAM +-0.000" in ham_txt
    assert "MDTN -" in ham_txt
    assert "CH-" in ham_txt

    # 2. Anh PNG mat bang ket cau cho Word/PDF
    png_bytes = render_structural_plan_png(info)
    assert png_bytes.startswith(b"\x89PNG") and len(png_bytes) > 5000

    # 3. Word & PDF dong bo H_ham, Dam nap ham, CH- va Cot ngan chieu nghi
    docx_bytes = export_report_to_word_bytes(info, results, building_analysis=res3d, boq_report=boq)
    with zipfile.ZipFile(io.BytesIO(docx_bytes)) as zf:
        doc_xml = zf.read("word/document.xml").decode("utf-8", errors="ignore")
    assert "H_hầm" in doc_xml
    assert "Dầm nắp hầm" in doc_xml
    assert "Cột ngắn chiếu nghỉ" in doc_xml

    pdf_bytes = export_report_to_pdf_bytes(info, results, building_analysis=res3d, boq_report=boq)
    assert pdf_bytes.startswith(b"%PDF-") and len(pdf_bytes) > 8000
