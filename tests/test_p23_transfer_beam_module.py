"""Kiểm thử tự động Đợt 5B — P2.3: Dầm chuyển / Cột cấy (Truyền tải, FEM, Cốt treo/Vai bò, 3D, BOQ/BBS, DXF)."""

from __future__ import annotations

import io
import ezdxf

from core.analysis.building_analysis import analyze_full_building
from core.analysis.load_transfer import build_full_load_transfer_report
from core.boq import BOQSettings
from core.boq.boq_aggregator import aggregate_project_boq
from core.design.transfer_beam_design import design_all_transfer_systems
from core.qa_qc_gatekeeper import evaluate_project_qa_qc
from core.rebar_bbs_generator import generate_project_bbs_items
from exporters.dxf_sketch_exporter import export_per_story_dxf_sheets_map
from exporters.pdf_report_exporter import export_report_to_pdf_bytes
from exporters.word_report_exporter import export_report_to_word_bytes
from models.geometry_model import BuildingGeometry
from models.project_model import PlantedColumnConfig, ProjectInfo
from models.result_model import ProjectResults
from ui.components.model_3d_viewer import build_building_3d_model_with_catalog
from utils.calc_notes import build_aux_calc_memo
from utils.project_io import load_project_from_bytes, serialize_project_bytes


def _make_transfer_project(extra_gk: float = 0.0, beam_h: int = 550) -> ProjectInfo:
    info = ProjectInfo()
    info.ensure_story_layouts()
    # Tăng chiều cao dầm chuyển tại Tầng 1 (đỡ Tầng 2) trục A nhịp 0
    bm0 = info.find_grid_beam(info.stories[0], "X", info.grid.y_labels[0], 0)
    if bm0 is not None:
        bm0.b_mm = 300
        bm0.h_mm = beam_h
    info.planted_columns = [
        PlantedColumnConfig(
            col_id="CC-1",
            enabled=True,
            transfer_story_index=0,
            end_story_index=len(info.stories) - 1,
            beam_direction="X",
            axis_label=info.grid.y_labels[0],
            span_index=0,
            pos_ratio=0.50,
            b_mm=250,
            h_mm=300,
            trib_area_m2=14.0,
            extra_gk_kN=extra_gk,
        )
    ]
    return info


def test_p23_disabled_empty_backward_compatible():
    info = ProjectInfo()
    assert info.planted_columns == []
    info.ensure_story_layouts()
    _, catalog = build_building_3d_model_with_catalog(info)
    assert not any(el["uid"].startswith("PCOL-") for el in catalog)
    sheets = export_per_story_dxf_sheets_map(info, ProjectResults())
    assert "KC-DC_DamChuyen_CotCay.dxf" not in sheets


def test_p23_load_transfer_and_fem_point_load_conservation():
    info_base = ProjectInfo()
    info_base.ensure_story_layouts()
    bm_base = info_base.find_grid_beam(info_base.stories[0], "X", info_base.grid.y_labels[0], 0)
    if bm_base is not None:
        bm_base.b_mm = 300
        bm_base.h_mm = 550

    info_pc = _make_transfer_project(extra_gk=0.0, beam_h=550)

    lt_base = build_full_load_transfer_report(info_base)
    lt_pc = build_full_load_transfer_report(info_pc)
    assert lt_pc.balance_ok is True
    assert lt_pc.total_source_des_kN > lt_base.total_source_des_kN

    fem_base = analyze_full_building(info_base, include_wind=False)
    fem_pc = analyze_full_building(info_pc, include_wind=False)
    # Bảo toàn tải trọng giữa Tab 2 và FEM Tab 3
    assert fem_pc.lt_vs_fem_diff_pct <= 1.0

    # Dầm chuyển ở Tầng 1 trục A nhịp 0 phải tăng mạnh mô-men nhịp và lực cắt do lực tập trung cột cấy
    geom_pc = info_pc.get_planted_column_geometry(info_pc.planted_columns[0])
    tb_id = geom_pc["transfer_beam_id"]
    b_env_base = next(b for b in fem_base.all_beam_envelopes if b.member_id == tb_id)
    b_env_pc = next(b for b in fem_pc.all_beam_envelopes if b.member_id == tb_id)
    assert b_env_pc.M_mid_pos_kNm > b_env_base.M_mid_pos_kNm + 20.0
    assert b_env_pc.V_max_kN > b_env_base.V_max_kN + 30.0


def test_p23_design_hanger_bentup_3d_boq_bbs_qa_exports():
    info = _make_transfer_project(extra_gk=120.0, beam_h=600)
    fem = analyze_full_building(info, include_wind=False)
    tb_list = design_all_transfer_systems(info, full_res=fem)
    assert len(tb_list) == 1
    tb = tb_list[0]

    assert tb.P_total_des_kN > 300.0
    assert tb.hanger_ok is True
    assert tb.needs_bentup_bars is True
    assert tb.local_bearing_ok is True
    assert tb.beam_shear_crush_ok is True
    assert tb.overall_status == "ĐẠT"

    results = ProjectResults(aux_results=[tb.to_dict()])

    # 1. JSON save/load
    raw = serialize_project_bytes(info, BuildingGeometry(), results)
    info2, _, _ = load_project_from_bytes(raw)
    assert len(info2.planted_columns) == 1
    assert info2.planted_columns[0].col_id == "CC-1"

    # 2. 3D Three.js có cột cấy bắt đầu từ Tầng 2 (z0 > 0)
    _, catalog = build_building_3d_model_with_catalog(info)
    pcol_el = next((el for el in catalog if el["uid"] == "PCOL-CC-1"), None)
    assert pcol_el is not None
    assert pcol_el["bbox"][2] > 2.0  # chân cột cấy nằm ở cao độ đỉnh Tầng 1

    # 3. BOQ & BBS 11.7m
    boq_on = aggregate_project_boq(info, results, BOQSettings())
    boq_off = aggregate_project_boq(info, ProjectResults(), BOQSettings())
    assert boq_on.kpi["total_concrete_gross_m3"] > boq_off.kpi["total_concrete_gross_m3"]
    assert boq_on.kpi["total_formwork_gross_m2"] > boq_off.kpi["total_formwork_gross_m2"]
    assert boq_on.kpi["total_rebar_gross_kg"] > boq_off.kpi["total_rebar_gross_kg"]

    bbs_items = generate_project_bbs_items(info, results)
    assert any("Cột cấy CC-1" in it.element_name for it in bbs_items)
    assert any("Cốt đai treo" in it.position_note for it in bbs_items)
    assert any("vai bò" in it.position_note.lower() for it in bbs_items)

    # 4. Thuyết minh, Word, PDF & DXF (tờ KC-DC)
    memo = build_aux_calc_memo(info, tb.to_dict())
    assert "Cốt treo chống giật đứt" in memo and "CC-1" in memo

    docx_bytes = export_report_to_word_bytes(info, results, boq_report=boq_on)
    assert docx_bytes[:2] == b"PK" and len(docx_bytes) > 5000

    pdf_bytes = export_report_to_pdf_bytes(info, results, boq_report=boq_on)
    assert pdf_bytes[:5] == b"%PDF-" and len(pdf_bytes) > 5000

    sheets = export_per_story_dxf_sheets_map(info, results, paper_size="A3")
    assert "KC-DC_DamChuyen_CotCay.dxf" in sheets
    dxf_doc = ezdxf.read(io.StringIO(sheets["KC-DC_DamChuyen_CotCay.dxf"].decode("utf-8")))
    assert len(list(dxf_doc.modelspace())) > 15

    # 5. QA/QC bắt lỗi khi Dầm chuyển không đạt
    from core.design.beam_design import design_beam
    from core.design.column_design import design_column

    bad_tb = dict(tb.to_dict())
    bad_tb["overall_status"] = "KHÔNG ĐẠT"
    res_bad = ProjectResults(
        slab_results=[{"panel_id": "S1", "overall_status": "ĐẠT", "est_deflection_mm": 5.0, "allow_deflection_mm": 20.0}],
        beam_results=[design_beam("D1", "Tầng 1", 4.0, 200, 400, 35.0, 28.0, 35.0, 45.0, "B25", "CB400-V", "CB240-T").to_dict()],
        column_results=[design_column("C1", "Tầng 1", 3.4, 250, 300, [(350.0, 20.0)], "B25", "CB400-V").to_dict()],
        foundation_results=[{"foundation_id": "M1", "overall_status": "ĐẠT"}],
        aux_results=[bad_tb],
    )
    qa = evaluate_project_qa_qc(info=info, results=res_bad, full_res=None, stale_parts=[])
    qc04 = next(c for c in qa["checks"] if c["code"] == "QC-04")
    assert qc04["status"] == "FAIL"
