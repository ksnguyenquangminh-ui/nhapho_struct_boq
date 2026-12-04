"""Kiểm thử hồi quy Đợt 8 — Động đất TCVN 9386:2012, Modal Eigenvalue 3D, DCM & Vá lỗi sót lại."""

from __future__ import annotations

import pytest

from core.analysis.building_analysis import analyze_full_building
from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.analysis.verification import verify_global_equilibrium_all_combos
from core.boq.unit_price_store import get_factory_unit_price_book, save_unit_price_book
from core.loads.dead_live_load import get_default_finishing_layers
from core.loads.load_combinations import SEISMIC_COMBO_CODES, get_standard_combinations
from core.loads.seismic_load import (
    calc_design_spectrum_Sd,
    calc_seismic_loads_by_story,
    evaluate_capacity_design_dcm,
    suggest_ground_type_from_soil,
)
from core.qa_qc_gatekeeper import evaluate_project_qa_qc
from core.workflow_state import STEP2_SUBTAB_NODES, STEP2_SUBTABS, commit_p2_subtab, is_p2_subtab_unlocked
from exporters.pdf_report_exporter import export_report_to_pdf_bytes
from exporters.word_report_exporter import export_report_to_word_bytes
from models.project_model import ProjectInfo, SpecialLoadItem
from models.result_model import ProjectResults
from ui.components.p2_ground_loads import build_step2_payload


def test_dot8_seismic_spectrum_and_base_shear_tcvn9386():
    """Kiểm chứng phổ thiết kế S_d(T) & lực cắt đáy F_b theo TCVN 9386:2012."""
    sd_plateau = calc_design_spectrum_Sd(0.40, 0.1 * 9.81, "C", q_factor=3.0)
    assert sd_plateau == pytest.approx(0.1 * 9.81 * 1.15 * (2.5 / 3.0), rel=1e-4)

    info = ProjectInfo()
    info.seismic.enabled = True
    info.seismic.agR_g = 0.0977
    info.seismic.ground_type = "C"
    info.seismic.behavior_factor_q = 3.0
    eq_x = calc_seismic_loads_by_story(info, direction="X")
    assert eq_x.base_shear_Fb_kN > 50.0
    assert abs(sum(r.force_kN for r in eq_x.story_rows) - eq_x.base_shear_Fb_kN) < 0.05
    assert eq_x.story_rows[0].story_shear_kN == pytest.approx(eq_x.base_shear_Fb_kN, abs=0.1)

    gt, _ = suggest_ground_type_from_soil(info)
    assert gt in ("A", "B", "C", "D", "E")


def test_dot8_seismic_toggle_2d_and_3d_modal_equilibrium_and_exporters():
    """Bật/tắt động đất hoạt động đồng bộ cho cả 2D và 3D, bảo toàn cân bằng ΣF=0, Modal 100% khối lượng và xuất Word/PDF."""
    layers = get_default_finishing_layers()
    info = ProjectInfo()
    info.seismic.enabled = True
    info.basement.enabled = True
    info.basement.mode = "ban_ham"
    info.elevator.enabled = True
    info.elevator.shaft_type = "vach_btct"

    c_off = {c.code for c in get_standard_combinations(1.0, include_wind=True, include_seismic=False)}
    c_on = {c.code for c in get_standard_combinations(1.0, include_wind=True, include_seismic=True)}
    assert not any(code in c_off for code in SEISMIC_COMBO_CODES)
    assert all(code in c_on for code in SEISMIC_COMBO_CODES)

    res2d = analyze_full_building(info, layers, include_wind=True, use_wall_layout=True, include_seismic=True)
    res3d = analyze_full_building_3d(info, layers, include_wind=True, use_wall_layout=True, rigid_diaphragm=True, res2d_ref=res2d, include_seismic=True)

    assert res2d.include_seismic is True
    assert res3d.include_seismic is True
    assert res3d.space_frame_summary["max_equilibrium_err_kN"] <= 0.05
    assert "EQ-1X" in res3d.space_frame_summary["combo_codes"]
    assert "EQ-4Y" in res3d.space_frame_summary["combo_codes"]

    fb0 = next(iter(res2d.frame_bundles.values()))
    assert "EQ-1" in fb0.combo_solutions and "EQ-2" in fb0.combo_solutions
    for row in verify_global_equilibrium_all_combos(fb0, include_sls=False):
        assert row.ok, f"2D eq fail {row.combo_code}: dFx={row.err_Fx_kN}"

    mod = res3d.modal_analysis
    assert mod.get("ok") is True
    assert mod["T1_s"] > 0.1
    assert mod["sum_UX_pct"] >= 99.0 and mod["sum_UY_pct"] >= 99.0 and mod["sum_RZ_pct"] >= 99.0
    assert len(mod["cm_cr_rows"]) == len(info.stories)

    qa3 = evaluate_project_qa_qc(info, ProjectResults(), full_res=res3d, stale_parts=[], finishing_layers=layers)
    qc02 = next(c for c in qa3["checks"] if c["code"] == "QC-02")
    qc03 = next(c for c in qa3["checks"] if c["code"] == "QC-03")
    assert qc02["status"] == "PASS"
    assert "Động đất" in qc03["detail"]

    doc_b = export_report_to_word_bytes(info, ProjectResults(), frame_bundle=fb0, finishing_layers=layers, building_analysis=res3d)
    pdf_b = export_report_to_pdf_bytes(info, ProjectResults(), frame_bundle=fb0, finishing_layers=layers, building_analysis=res3d)
    assert len(doc_b) > 5000 and len(pdf_b) > 5000


def test_dot8_step2_workflow_seismic_subtab_and_payload_dirty_fix():
    """Khóa tuần tự Bước 2 gồm đủ 5 sub-tab (có seismic) và build_step2_payload bắt đúng wind_gf/parapet/special_loads/seismic."""
    assert [k for k, _ in STEP2_SUBTABS] == ["slab", "wall", "wind", "seismic", "basement", "transfer"]
    assert "step2_seismic" in STEP2_SUBTAB_NODES

    store = {}
    assert is_p2_subtab_unlocked("slab", store=store) is True
    assert is_p2_subtab_unlocked("seismic", store=store) is False
    commit_p2_subtab("slab", {"a": 1}, store=store)
    commit_p2_subtab("wall", {"a": 1}, store=store)
    commit_p2_subtab("wind", {"a": 1}, store=store)
    assert is_p2_subtab_unlocked("seismic", store=store) is True
    assert is_p2_subtab_unlocked("transfer", store=store) is False
    commit_p2_subtab("seismic", {"a": 1}, store=store)
    assert is_p2_subtab_unlocked("basement", store=store) is True
    assert is_p2_subtab_unlocked("transfer", store=store) is False
    commit_p2_subtab("basement", {"a": 1}, store=store)
    assert is_p2_subtab_unlocked("transfer", store=store) is True

    info = ProjectInfo()
    layers = get_default_finishing_layers()
    p1 = build_step2_payload(info, layers)
    info.wind_gf = 0.92
    info.parapet_height_m = 1.4
    info.seismic.agR_g = 0.12
    info.special_loads.append(SpecialLoadItem(load_id="SP1", name="Bồn nước", story_index=3, bay_key="0-1", gk_kN=12.0, qk_kN=20.0))
    p2 = build_step2_payload(info, layers)
    assert p1["wind_gust_factor"] != p2["wind_gust_factor"]
    assert p1["wind_parapet_height_m"] != p2["wind_parapet_height_m"]
    assert p1["seismic"]["agR_g"] != p2["seismic"]["agR_g"]
    assert p1["special_loads"] != p2["special_loads"]


def test_dot8_dcm_capacity_check_and_public_web_mode_guard(monkeypatch):
    """Kiểm tra hàm đánh giá DCM (Cột khỏe–Dầm yếu, nu_d) và chế độ PUBLIC_WEB_MODE không ghi ổ đĩa chung."""
    info = ProjectInfo()
    cols = [
        {"col_id": "C1-A-T1", "story_name": "Tầng 1", "axis_label": "1-A", "b_mm": 250, "h_mm": 350, "height_m": 3.8, "rebar_count": 6, "rebar_diam_mm": 18, "N_design_kN": 520.0, "Mx_max_kNm": 45.0, "My_max_kNm": 18.0},
        {"col_id": "C1-A-T2", "story_name": "Tầng 2", "axis_label": "1-A", "b_mm": 250, "h_mm": 350, "height_m": 3.4, "rebar_count": 6, "rebar_diam_mm": 18, "N_design_kN": 380.0, "Mx_max_kNm": 35.0, "My_max_kNm": 14.0},
    ]
    beams = [
        {"beam_id": "DC-A-T1", "story_name": "Tầng 1", "beam_type": "Dầm chính", "b_mm": 200, "h_mm": 400, "top_left": {"As_prov_mm2": 628.0}, "top_right": {"As_prov_mm2": 628.0}, "bot_mid": {"As_prov_mm2": 402.0}},
    ]
    dcm = evaluate_capacity_design_dcm(info, beams, cols)
    assert dcm["max_nu_d"] <= 0.65
    assert len(dcm["scwb_rows"]) >= 1

    monkeypatch.setenv("PUBLIC_WEB_MODE", "1")
    ts = save_unit_price_book(get_factory_unit_price_book(), store_path=None)
    assert isinstance(ts, str) and len(ts) >= 10
