"""Kiểm thử P2.1: Module Thang máy gia đình (Hố pit + Khung/Vách giếng + Dầm đỉnh) đồng bộ Toàn tuyến."""

from core.analysis.building_analysis import analyze_full_building
from core.analysis.load_transfer import build_full_load_transfer_report
from core.boq.bbs_cost_sync import sync_boq_report_with_bbs
from core.boq.boq_aggregator import aggregate_project_boq
from core.design.elevator_design import design_elevator_system
from core.rebar_bbs_generator import generate_project_bbs_items
from exporters.dxf_sketch_exporter import export_sketches_to_dxf_bytes
from exporters.pdf_report_exporter import export_report_to_pdf_bytes
from exporters.word_report_exporter import export_report_to_word_bytes
from models.geometry_model import BuildingGeometry
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.components.model_3d_viewer import build_building_3d_model_with_catalog
from utils.calc_notes import build_aux_calc_memo
from utils.project_io import load_project_from_bytes, serialize_project_bytes


def _make_elevator_project(shaft_type: str = "khung_btct") -> ProjectInfo:
    info = ProjectInfo(project_name="Nhà phố 4 tầng Thang máy P2.1")
    info.ensure_story_layouts(force_reset=True)
    info.stairwell.enabled = True
    info.stairwell.stair_type_code = "3_ve_chu_U"
    info.stairwell.full_bay = True
    info.elevator.enabled = True
    info.elevator.capacity_kg = 450
    info.elevator.shaft_type = shaft_type
    info.elevator.inside_stair_u3 = True
    info.elevator.pit_depth_m = 1.4
    info.elevator.start_story_index = 0
    info.elevator.end_story_index = len(info.stories) - 1
    return info


def test_p21_elevator_design_frame_and_shearwall_modes():
    info_fr = _make_elevator_project("khung_btct")
    r_fr = design_elevator_system(info_fr)
    assert r_fr.overall_status == "ĐẠT"
    assert r_fr.pit_buoyancy_ok is True
    assert r_fr.pit_crack_ok is True
    assert r_fr.pit_crack_a_crc_mm <= 0.20
    assert "Ø" in r_fr.pit_slab_rebar_label
    assert "Ø" in r_fr.shaft_col_rebar
    assert r_fr.overhead_beam_status == "ĐẠT"
    assert r_fr.total_concrete_m3 > 2.0

    info_wl = _make_elevator_project("vach_btct")
    r_wl = design_elevator_system(info_wl)
    assert r_wl.overall_status == "ĐẠT"
    assert r_wl.shaft_concrete_m3 > r_fr.shaft_concrete_m3
    assert "2 lớp" in r_wl.shaft_wall_rebar_v

    memo = build_aux_calc_memo(info_fr, r_fr.to_dict())
    assert "Hố pit BTCT chống thấm" in memo and "Dầm đỉnh móc treo" in memo


def test_p21_elevator_syncs_load_transfer_fem_3d_boq_bbs_and_exporters():
    info_no_ev = _make_elevator_project("khung_btct")
    info_no_ev.elevator.enabled = False
    lt_base = build_full_load_transfer_report(info_no_ev)

    info = _make_elevator_project("khung_btct")
    lt_ev = build_full_load_transfer_report(info)
    assert lt_ev.balance_ok is True
    assert lt_ev.balance_err_des_kN <= 0.1
    assert lt_ev.total_at_foundations_des_kN > lt_base.total_at_foundations_des_kN + 40.0

    # Đồng bộ FEM Tab 3 với Truyền tải Tab 2
    full_res = analyze_full_building(info)
    assert full_res.lt_vs_fem_diff_pct <= 1.0

    # JSON roundtrip bảo toàn ElevatorConfig
    raw = serialize_project_bytes(info, BuildingGeometry(), ProjectResults())
    loaded, _, _ = load_project_from_bytes(raw)
    assert loaded.elevator.enabled is True
    assert loaded.elevator.capacity_kg == 450
    assert loaded.elevator.pit_depth_m == 1.4

    # 3D catalog có đủ Hố pit, Giếng thang và Dầm đỉnh
    _, catalog = build_building_3d_model_with_catalog(info)
    uids = {c["uid"] for c in catalog}
    assert {"ELEV-PIT", "ELEV-SHAFT", "ELEV-OVERHEAD"}.issubset(uids)

    # BOQ & BBS 11.7m đồng bộ đầy đủ thang máy
    res = ProjectResults()
    ev_res = design_elevator_system(info)
    res.aux_results = [ev_res.to_dict()]
    boq = aggregate_project_boq(info, res)
    assert any("Thang máy 450kg" in x.element_name for x in boq.concrete_items)
    assert any("Thang máy 450kg" in x.element_name for x in boq.formwork_items)
    assert any("Thang máy 450kg" in x.element_name for x in boq.rebar_items)

    bbs = generate_project_bbs_items(info, res)
    assert any("Hố pit" in it.element_name for it in bbs)
    assert any("Dầm đỉnh" in it.element_name for it in bbs)
    sync_info = sync_boq_report_with_bbs(info, res, boq)
    assert sync_info["synced"] is True

    # Xuất Word, PDF và DXF đều sạch và chứa chi tiết thang máy
    dxf_bytes = export_sketches_to_dxf_bytes(info, res)
    assert b"THANG MAY 450KG" in dxf_bytes
    assert b"CHI TIET HO PIT THANG MAY 450KG" in dxf_bytes

    word_bytes = export_report_to_word_bytes(info, res, boq_report=boq)
    assert len(word_bytes) > 10_000
    pdf_bytes = export_report_to_pdf_bytes(info, res, boq_report=boq)
    assert pdf_bytes.startswith(b"%PDF-")
