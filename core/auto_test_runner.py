"""Chế độ Test tự động trọn quy trình 6 bước bằng bộ giải thật & Khôi phục sạch về ban đầu (Đợt 6.6)."""

from __future__ import annotations

from typing import Any, Dict

from core.analysis.building_analysis import analyze_full_building
from core.analysis.load_transfer import build_full_load_transfer_report
from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.boq import BOQSettings
from core.boq.bbs_cost_sync import sync_boq_report_with_bbs
from core.boq.boq_aggregator import aggregate_project_boq
from core.loads.dead_live_load import get_default_finishing_layers
from core.qa_qc_gatekeeper import evaluate_project_qa_qc
from core.workflow_state import (
    mark_all_nodes_confirmed_for_auto_test,
    unlock_all_nodes_for_loaded_project,
)
from models.geometry_model import BuildingGeometry
from models.project_model import ProjectInfo
from models.result_model import ProjectResults

AUTO_TEST_SCENARIOS: Dict[str, str] = {
    "standard_3d": "Nhà phố 4 tầng chuẩn (FEM 2D + 3D)",
    "basement_elev_3d": "Nhà phố 4 tầng Bán hầm + Thang máy vách BTCT (FEM 2D + 3D)",
}

_EXTRA_RESET_KEYS = (
    "building_analysis_2d",
    "building_analysis_3d",
    "_p3_active_mode",
    "_p3_solved_2d_sig",
    "_p3_solved_3d_sig",
    "_p3_solved_2d_opts",
    "_p3_solved_3d_opts",
    "_p3_solved_sig_2d",
    "_p3_solved_sig_3d",
    "_p3_solved_opts_2d",
    "_p3_solved_opts_3d",
    "_p3_solved_diaph_3d",
    "slab_layers",
    "boq_settings",
    "_visited_steps",
    "_wf_status_cache_rid",
    "_wf_status_cache_val",
    "_sb_proj_bytes_key",
    "_sb_proj_bytes_val",
    "_workflow_flash_msg",
    "_sb_io_flash",
    "_p4_flash_msg",
    "_p5_flash_msg",
    "_auto_test_mode",
    "_auto_test_scenario",
    "_auto_test_summary",
    "_cur_model_sig",
)


def _build_demo_project(scenario_key: str) -> ProjectInfo:
    info = ProjectInfo()
    info.analysis_mode = "3D"
    info.rigid_diaphragm_3d = True
    if scenario_key == "basement_elev_3d":
        info.project_name = "TEST TỰ ĐỘNG — Nhà phố 4 tầng Bán hầm & Thang máy BTCT"
        info.basement.enabled = True
        info.basement.mode = "ban_ham"
        info.elevator.enabled = True
        info.elevator.shaft_type = "vach_btct"
        if hasattr(info, "sync_substructure_with_grid"):
            info.sync_substructure_with_grid()
    else:
        info.project_name = "TEST TỰ ĐỘNG — Nhà phố 4 tầng chuẩn (Khung 3D)"
    return info


def run_auto_test_6_steps(state: Dict[str, Any], scenario_key: str = "standard_3d") -> Dict[str, Any]:
    """
    Chạy tự động trọn vẹn 6 bước bằng bộ giải thật:
    Bước 1 (Khởi tạo mô hình) -> Bước 2 (Truyền tải 4 cấp) -> Bước 3 (FEM 2D & 3D) ->
    Bước 4 (Thiết kế thép toàn nhà) -> Bước 5 (BOQ + BBS 11.7m) -> Bước 6 (QA/QC Gatekeeper).
    """
    from app import clear_derived_caches
    from ui.components.p4_design_helpers import _compute_structural_sig_p4, _compute_sync_sig
    from ui.pages.p4_rebar_design import _run_all_step4_design
    from ui.pages.p5_boq import compute_boq_sync_sig

    # 1. Khởi tạo dự án mẫu sạch & tăng version để đồng bộ widget key
    clear_derived_caches(state)
    for k in _EXTRA_RESET_KEYS:
        state.pop(k, None)

    info = _build_demo_project(scenario_key)
    geom = BuildingGeometry()
    results = ProjectResults()
    layers = get_default_finishing_layers()
    ver = int(state.get("project_version", 0)) + 1

    state["project_info"] = info
    state["geometry"] = geom
    state["results"] = results
    state["slab_layers"] = layers
    state["project_version"] = ver
    state["_app_synced_project_ver"] = ver

    # 2. Bước 2 — Chạy Sơ đồ truyền tải 4 cấp thật
    lt_report = build_full_load_transfer_report(info, layers)
    state["_lt_cache_report"] = lt_report

    # 3. Bước 3 — Giải song song cả FEM 2D và FEM 3D thật (để Tab 2D, Tab 3D & Tab So sánh đều có đủ kết quả)
    struct_sig = _compute_structural_sig_p4(info, layers)
    _eq_on_at = bool(getattr(getattr(info, "seismic", None), "enabled", False))
    res2d = analyze_full_building(
        info=info,
        finishing_layers=layers,
        include_wind=True,
        use_wall_layout=True,
        include_seismic=_eq_on_at,
    )
    res3d = analyze_full_building_3d(
        info=info,
        finishing_layers=layers,
        include_wind=True,
        use_wall_layout=True,
        rigid_diaphragm=True,
        res2d_ref=res2d,
        include_seismic=_eq_on_at,
    )
    state["building_analysis_2d"] = res2d
    state["building_analysis_3d"] = res3d
    state["building_analysis"] = res3d
    state["_p3_solved_sig"] = struct_sig
    state["_p3_solved_2d_sig"] = struct_sig
    state["_p3_solved_3d_sig"] = struct_sig
    state["_p3_solved_opts"] = (True, True, _eq_on_at)
    state["_p3_solved_2d_opts"] = (True, True, _eq_on_at)
    state["_p3_solved_3d_opts"] = (True, True, _eq_on_at)
    state["_p3_solved_diaph_3d"] = True
    state["_p3_active_mode"] = "3D"
    if res2d.frame_bundles:
        state["frame_bundle"] = next(iter(res2d.frame_bundles.values()))

    # 4. Bước 4 — Chạy thiết kế cốt thép đồng bộ toàn nhà thật
    p4_stats = _run_all_step4_design(info, geom, results, ver)
    model_sig = _compute_sync_sig(info, layers)
    state["p4_slab_sync_sig"] = model_sig
    state["p4_beam_sync_sig"] = model_sig
    state["p4_col_sync_sig"] = model_sig
    state["p4_fnd_sync_sig"] = model_sig

    # 5. Bước 5 — Chạy Bóc tách BOQ + Hợp nhất BBS cắt thép 11.7m thật
    boq_cfg = BOQSettings()
    boq_report = aggregate_project_boq(info, results, boq_cfg)
    bbs_sync = sync_boq_report_with_bbs(info, results, boq_report, boq_cfg)
    state["boq_settings"] = boq_cfg
    state["boq_report"] = boq_report
    state["boq_bbs_sync_info"] = bbs_sync
    state["boq_sync_sig"] = compute_boq_sync_sig(info, results, boq_cfg, sync_bbs_rebar=True)
    if hasattr(results, "boq_summary"):
        results.boq_summary.total_concrete_m3 = round(float(boq_report.kpi.get("total_concrete_gross_m3", 0.0)), 2)
        results.boq_summary.total_rebar_kg = round(float(boq_report.kpi.get("total_rebar_gross_kg", 0.0)), 1)
        results.boq_summary.total_formwork_m2 = round(float(boq_report.kpi.get("total_formwork_gross_m2", 0.0)), 2)

    # 6. Bước 6 — Chạy QA/QC Gatekeeper thật & mở khóa đủ 6 bước
    qa = evaluate_project_qa_qc(info, results, full_res=res3d, stale_parts=[], finishing_layers=layers, boq_settings=boq_cfg)
    mark_all_nodes_confirmed_for_auto_test(store=state)

    summary = {
        "scenario_key": scenario_key,
        "scenario_label": AUTO_TEST_SCENARIOS.get(scenario_key, scenario_key),
        "lt_des_kN": round(float(lt_report.total_at_foundations_des_kN), 1),
        "fem_3d_base_kN": round(float(res3d.total_fem_base_N_uls1_x_kN), 1),
        "drift_x_3d_mm": round(float(res3d.max_drift_x_mm), 2),
        "drift_y_3d_mm": round(float(res3d.max_drift_y_mm), 2),
        "n_slabs": int(p4_stats.get("n_slabs", 0)),
        "n_beams": int(p4_stats.get("n_beams", 0)),
        "n_cols": int(p4_stats.get("n_cols", 0)),
        "n_fnds": int(p4_stats.get("n_fnds", 0)),
        "n_stairs": int(p4_stats.get("n_stairs", 0)),
        "concrete_m3": round(float(boq_report.kpi.get("total_concrete_gross_m3", 0.0)), 2),
        "rebar_kg": round(float(boq_report.kpi.get("total_rebar_gross_kg", 0.0)), 1),
        "bbs_marks": int(bbs_sync.get("n_marks", 0)) if isinstance(bbs_sync, dict) else 0,
        "qa_status": (
            "FAIL"
            if int(qa.get("fail_count", 0) or 0) > 0
            else ("WARN" if int(qa.get("warn_count", 0) or 0) > 0 else "PASS")
        ),
        "qa_pass": int(qa.get("pass_count", 0) or 0),
        "qa_warn": int(qa.get("warn_count", 0) or 0),
        "qa_fail": int(qa.get("fail_count", 0) or 0),
    }
    state["_auto_test_mode"] = True
    state["_auto_test_scenario"] = scenario_key
    state["_auto_test_summary"] = summary
    state["_wf_status_cache_rid"] = None
    state["_wf_status_cache_val"] = None
    return summary


def reset_auto_test_to_initial(state: Dict[str, Any], first_step_label: str) -> None:
    """Tắt Chế độ Test tự động và khôi phục sạch ứng dụng về trạng thái ban đầu (Bước 1 mặc định)."""
    from app import clear_derived_caches

    clear_derived_caches(state)
    for k in _EXTRA_RESET_KEYS:
        state.pop(k, None)

    ver = int(state.get("project_version", 0)) + 1
    state["project_info"] = ProjectInfo()
    state["geometry"] = BuildingGeometry()
    state["results"] = ProjectResults()
    state["project_version"] = ver
    state["_app_synced_project_ver"] = ver
    state["nav_step"] = first_step_label
    unlock_all_nodes_for_loaded_project(has_results=False, store=state)
    state["_workflow_flash_msg"] = "🔄 Đã tắt Chế độ Test và khôi phục sạch ứng dụng về trạng thái ban đầu (Bước 1)."
