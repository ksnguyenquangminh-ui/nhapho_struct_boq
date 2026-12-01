"""Kiểm thử tự động Đợt 5A — P2.2: Module Bán hầm / Tầng hầm BTCT."""

from __future__ import annotations

import io
import ezdxf

from core.boq import BOQSettings
from core.boq.boq_aggregator import aggregate_project_boq
from core.design.basement_design import design_basement_system
from core.qa_qc_gatekeeper import evaluate_project_qa_qc
from core.rebar_bbs_generator import generate_project_bbs_items
from exporters.dxf_sketch_exporter import export_per_story_dxf_sheets_map
from exporters.pdf_report_exporter import export_report_to_pdf_bytes
from exporters.word_report_exporter import export_report_to_word_bytes
from models.geometry_model import BuildingGeometry
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.components.model_3d_viewer import build_building_3d_model_with_catalog
from utils.calc_notes import build_aux_calc_memo
from utils.project_io import load_project_from_bytes, serialize_project_bytes


def _make_basement_project(mode: str = "ban_ham", zw: float = 2.0, anti: str = "tu_trong_ket_cau") -> ProjectInfo:
    info = ProjectInfo()
    info.ensure_story_layouts()
    info.basement.enabled = True
    info.basement.mode = mode
    info.basement.clear_height_m = 2.5
    info.basement.buried_depth_m = 1.8 if mode == "ban_ham" else 2.5
    info.basement.wall_thick_mm = 250
    info.basement.bottom_slab_mm = 300
    info.basement.surcharge_q_kPa = 10.0
    info.basement.soil_phi_deg = 24.0
    info.basement.water_table_depth_m = zw
    info.basement.anti_uplift_method = anti
    info.basement.has_ramp = True
    return info


def test_p22_disabled_by_default_backward_compatible():
    info = ProjectInfo()
    assert info.basement.enabled is False
    info.ensure_story_layouts()
    _, catalog = build_building_3d_model_with_catalog(info)
    assert not any(el["uid"].startswith("BSM-") for el in catalog)
    sheets = export_per_story_dxf_sheets_map(info, ProjectResults())
    assert "KC-HAM_TangHam_TuongChan.dxf" not in sheets


def test_p22_basement_mechanics_water_table_and_anti_uplift():
    info_dry = _make_basement_project(mode="ham_chim", zw=3.5, anti="tu_trong_ket_cau")
    info_wet = _make_basement_project(mode="ham_chim", zw=0.3, anti="tu_trong_ket_cau")

    r_dry = design_basement_system(info_dry)
    r_wet = design_basement_system(info_wet)

    assert r_dry.overall_status == "ĐẠT"
    assert r_dry.buoyancy_ok is True
    assert r_dry.wall_crack_a_crc_mm <= 0.20
    assert r_dry.slab_crack_a_crc_mm <= 0.20

    assert r_wet.p_wall_des_max_kPa > r_dry.p_wall_des_max_kPa
    assert r_wet.wall_M_sup_des_kNm_m > r_dry.wall_M_sup_des_kNm_m
    assert r_wet.uplift_force_kN > 0.0
    assert r_wet.buoyancy_sf < r_dry.buoyancy_sf

    info_anc = _make_basement_project(mode="ham_chim", zw=0.3, anti="coc_neo_chong_noi")
    info_anc.basement.anchor_pile_count = 16
    info_anc.basement.anchor_pile_tension_kN = 150.0
    r_anc = design_basement_system(info_anc)
    assert r_anc.anchor_resisting_kN > 0.0
    assert r_anc.buoyancy_sf > r_wet.buoyancy_sf
    assert r_anc.buoyancy_ok is True


def test_p22_end_to_end_sync_io_3d_boq_bbs_qa_exports():
    info = _make_basement_project(mode="ban_ham", zw=1.2, anti="tu_trong_ket_cau")
    bm_res = design_basement_system(info)
    results = ProjectResults(aux_results=[bm_res.to_dict()])

    raw = serialize_project_bytes(info, BuildingGeometry(), results)
    info2, _, _ = load_project_from_bytes(raw)
    assert info2.basement.enabled is True
    assert info2.basement.wall_thick_mm == 250
    assert info2.basement.water_table_depth_m == 1.2

    _, catalog = build_building_3d_model_with_catalog(info)
    uids = {el["uid"] for el in catalog}
    assert "BSM-SLAB" in uids
    assert {"BSM-WALL-L", "BSM-WALL-R", "BSM-WALL-F", "BSM-WALL-B"}.issubset(uids)

    boq_on = aggregate_project_boq(info, results, BOQSettings())
    boq_off = aggregate_project_boq(info, ProjectResults(), BOQSettings())
    assert boq_on.kpi["total_excavation_m3"] > boq_off.kpi["total_excavation_m3"]
    assert boq_on.kpi["total_concrete_gross_m3"] > boq_off.kpi["total_concrete_gross_m3"]
    assert boq_on.kpi["total_formwork_gross_m2"] > boq_off.kpi["total_formwork_gross_m2"]
    assert boq_on.kpi["total_rebar_gross_kg"] > boq_off.kpi["total_rebar_gross_kg"]

    bbs_items = generate_project_bbs_items(info, results)
    assert any("Vách chắn" in it.element_name for it in bbs_items)
    assert any("Bản đáy" in it.element_name for it in bbs_items)
    assert any("Ram dốc" in it.element_name for it in bbs_items)

    memo = build_aux_calc_memo(info, bm_res.to_dict())
    assert "Tường chắn đất BTCT" in memo and "0.20" in memo

    docx_bytes = export_report_to_word_bytes(info, results, boq_report=boq_on)
    assert docx_bytes[:2] == b"PK" and len(docx_bytes) > 5000

    pdf_bytes = export_report_to_pdf_bytes(info, results, boq_report=boq_on)
    assert pdf_bytes[:5] == b"%PDF-" and len(pdf_bytes) > 5000

    sheets = export_per_story_dxf_sheets_map(info, results, paper_size="A3")
    assert "KC-HAM_TangHam_TuongChan.dxf" in sheets
    dxf_doc = ezdxf.read(io.StringIO(sheets["KC-HAM_TangHam_TuongChan.dxf"].decode("utf-8")))
    assert len(list(dxf_doc.modelspace())) > 20

    from core.design.beam_design import design_beam
    from core.design.column_design import design_column

    ok_slab = [{"panel_id": "S1", "overall_status": "ĐẠT", "est_deflection_mm": 5.0, "allow_deflection_mm": 20.0}]
    ok_beam = [design_beam("D1", "Tầng 1", 4.0, 200, 400, 35.0, 28.0, 35.0, 45.0, "B25", "CB400-V", "CB240-T").to_dict()]
    ok_col = [design_column("C1", "Tầng 1", 3.4, 250, 300, [(350.0, 20.0)], "B25", "CB400-V").to_dict()]
    ok_fnd = [{"foundation_id": "M1", "overall_status": "ĐẠT"}]

    res_ok = ProjectResults(
        slab_results=ok_slab,
        beam_results=ok_beam,
        column_results=ok_col,
        foundation_results=ok_fnd,
        aux_results=[bm_res.to_dict()],
    )
    qa_ok = evaluate_project_qa_qc(info=info, results=res_ok, full_res=None, stale_parts=[])
    qc04_ok = next(c for c in qa_ok["checks"] if c["code"] == "QC-04")
    assert qc04_ok["status"] == "PASS"

    bad_bm = dict(bm_res.to_dict())
    bad_bm["overall_status"] = "KHÔNG ĐẠT"
    res_bad = ProjectResults(
        slab_results=ok_slab,
        beam_results=ok_beam,
        column_results=ok_col,
        foundation_results=ok_fnd,
        aux_results=[bad_bm],
    )
    qa_bad = evaluate_project_qa_qc(info=info, results=res_bad, full_res=None, stale_parts=[])
    qc04_bad = next(c for c in qa_bad["checks"] if c["code"] == "QC-04")
    assert qc04_bad["status"] == "FAIL"
