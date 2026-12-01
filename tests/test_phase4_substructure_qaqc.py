"""Kiểm thử Giai đoạn 4: Thiết kế thép Cổ móng (CM) & Đà kiềng (DK), đồng bộ BBS/Word và QA/QC Gatekeeper 6 tiêu chí."""

import io
import docx

from core.analysis.building_analysis import analyze_full_building
from core.boq.boq_aggregator import aggregate_project_boq
from core.design.beam_design import design_beam
from core.design.foundation_design import design_isolated_footing
from core.design.slab_design import SlabPanel, design_slab_panel
from core.qa_qc_gatekeeper import evaluate_project_qa_qc
from core.rebar_bbs_generator import generate_project_bbs_items
from exporters.word_report_exporter import export_report_to_word_bytes
from models.geometry_model import BuildingGeometry
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.pages.p4_rebar_design import _design_column_two_directions, design_neck_columns_and_tie_beams
from utils.project_io import load_project_from_bytes, serialize_project_bytes


def _docx_text(raw: bytes) -> str:
    doc = docx.Document(io.BytesIO(raw))
    out = [p.text for p in doc.paragraphs]
    for t in doc.tables:
        for r in t.rows:
            out.append(" | ".join(c.text.strip() for c in r.cells))
    return "\n".join(out)


def test_phase4_neck_and_tie_beam_design_bbs_sync_and_json_roundtrip():
    info = ProjectInfo()
    info.soil.foundation_neck_height_m = 1.2
    info.ensure_story_layouts(force_reset=True)
    full_res = analyze_full_building(info, include_wind=True, use_wall_layout=True)

    col_results = [_design_column_two_directions(c, info, 0.8) for c in full_res.all_column_envelopes]
    # Tăng giả lập thép cột Tầng 1 trục 1-A lên 6Ø20 để kiểm chứng Cổ móng tự động đồng bộ ≥ Tầng 1
    first_st = info.stories[0].name
    for cr in col_results:
        if cr["story_name"] == first_st and cr["axis_label"] == "1-A":
            cr["rebar_count"] = 6
            cr["rebar_diam_mm"] = 20
            cr["rebar_label"] = "6Ø20"
            cr["As_total_prov_mm2"] = 1885.0

    nk_res, dk_res = design_neck_columns_and_tie_beams(info, full_res, col_results, psi_val=0.8)
    assert len(nk_res) == len(full_res.all_neck_column_envelopes) and len(nk_res) > 0
    assert len(dk_res) == len(full_res.all_tie_beam_envelopes) and len(dk_res) > 0

    nk_1a = next(x for x in nk_res if x["axis_label"] == "1-A")
    assert nk_1a["rebar_count"] == 6 and nk_1a["rebar_diam_mm"] == 20
    assert nk_1a["As_total_prov_mm2"] >= 1885.0

    res = ProjectResults()
    res.column_results = col_results
    res.neck_column_results = nk_res
    res.tie_beam_results = dk_res
    res.foundation_results = [
        design_isolated_footing(foundation_id="M1", axis_id="1-A", N_std_kN=420.0, N_design_kN=540.0, M_design_kNm=24.0, col_b_mm=200, col_h_mm=300, R0_kPa=180.0, Df_m=1.5, concrete_grade="B25", rebar_grade="CB400-V", Mx_design_kNm=18.0, My_design_kNm=24.0, Mx_std_kNm=18.0, My_std_kNm=24.0).to_dict()
    ]

    # Kiểm tra BBS nhận đúng thép chờ Cổ móng (6Ø20) & thép Đà kiềng từ Bước 4
    bbs = generate_project_bbs_items(info, res)
    starter_1a = next(b for b in bbs if "Thép chờ cổ cột" in b.position_note and "1-A" in b.element_name)
    assert starter_1a.diameter_mm == 20 and starter_1a.bars_per_element == 6
    assert starter_1a.source_tag == "🤖 Mặc định"

    dk_bbs = [b for b in bbs if b.component_group == "Đà kiềng"]
    assert len(dk_bbs) >= 2
    assert any(b.source_tag == "🤖 Mặc định" for b in dk_bbs)

    # Kiểm tra lưu/đọc JSON giữ nguyên neck_column_results & tie_beam_results
    raw_json = serialize_project_bytes(info, BuildingGeometry(), res)
    _, _, loaded_res = load_project_from_bytes(raw_json)
    assert len(loaded_res.neck_column_results) == len(nk_res)
    assert len(loaded_res.tie_beam_results) == len(dk_res)


def test_phase4_qa_qc_gatekeeper_and_word_report_embedding():
    info = ProjectInfo()
    info.soil.foundation_neck_height_m = 1.1
    info.ensure_story_layouts(force_reset=True)
    full_res = analyze_full_building(info, include_wind=True, use_wall_layout=True)

    res = ProjectResults()
    res.slab_results = [
        design_slab_panel(SlabPanel("S1", info.stories[0].name, 4.0, 4.5, 120), "B25", "CB300-V").to_dict()
    ]
    res.beam_results = [
        design_beam(
            "DC-A(1-2)-T1", info.stories[0].name, 4.5, 200, 400, 40.0, 35.0, 40.0, 55.0, "B25", "CB400-V", "CB240-T"
        ).to_dict()
    ]
    res.column_results = [_design_column_two_directions(c, info, 0.8) for c in full_res.all_column_envelopes]
    res.neck_column_results, res.tie_beam_results = design_neck_columns_and_tie_beams(
        info, full_res, res.column_results, psi_val=0.8
    )
    res.foundation_results = [
        design_isolated_footing(foundation_id="M1", axis_id="1-A", N_std_kN=420.0, N_design_kN=540.0, M_design_kNm=24.0, col_b_mm=200, col_h_mm=300, R0_kPa=180.0, Df_m=1.5, concrete_grade="B25", rebar_grade="CB400-V", Mx_design_kNm=18.0, My_design_kNm=24.0, Mx_std_kNm=18.0, My_std_kNm=24.0).to_dict()
    ]

    qa_clean = evaluate_project_qa_qc(info, res, full_res=full_res, stale_parts=[])
    assert qa_clean["total_count"] == 8
    assert [c["code"] for c in qa_clean["checks"]] == ["QC-01", "QC-02", "QC-03", "QC-04", "QC-05", "QC-06", "QC-07", "QC-08"]
    assert qa_clean["checks"][0]["status"] == "PASS"
    assert qa_clean["checks"][5]["status"] == "PASS"
    assert qa_clean["checks"][6]["code"] == "QC-07"
    assert qa_clean["checks"][7]["code"] == "QC-08"

    # Nếu có mục lệch đồng bộ -> QC-06 phải báo FAIL và không cho ready_for_submission
    qa_stale = evaluate_project_qa_qc(info, res, full_res=full_res, stale_parts=["Nội lực FEM (Bước 3)"])
    assert qa_stale["checks"][5]["status"] == "FAIL"
    assert qa_stale["ready_for_submission"] is False

    # Xuất Word phải chứa Bảng 0.2 QA/QC + Bảng 3.2b Đà kiềng + Bảng 3.3b Cổ móng
    boq = aggregate_project_boq(info, res)
    w_bytes = export_report_to_word_bytes(info, res, boq_report=boq, building_analysis=full_res)
    w_txt = _docx_text(w_bytes)
    assert "Bảng 0.2. Phiếu Kiểm soát Chất lượng Hồ sơ" in w_txt
    assert "Bảng 3.2b. Thiết kế Cốt thép Hệ Đà kiềng" in w_txt
    assert "Bảng 3.3b. Thiết kế Cốt thép đốt cột Cổ móng" in w_txt
