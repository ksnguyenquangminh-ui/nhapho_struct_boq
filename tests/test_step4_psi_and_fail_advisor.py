"""Kiểm thử độc lập trọn mạch: Hướng dẫn ψ TCVN 5574:2018 & Bộ cảnh báo nâng kích thước Bước 4 -> Bước 1 -> Bước 2..6."""

from core.analysis.load_transfer import build_full_load_transfer_report
from core.design.column_design import design_column
from core.design.preliminary_sizing import apply_detailed_preliminary_to_project, calc_preliminary_sizing
from models.project_model import ProjectInfo, make_beam_full_id, make_column_axis_id
from models.result_model import ProjectResults
from ui.components.sidebar import STEPS
from ui.components.step4_failure_advisor import (
    STALE_RECALC_SENTINEL,
    apply_failed_size_upgrades,
    collect_failed_elements,
    invalidate_all_design_runs_for_recalc,
    redirect_to_step1_input_tab,
    sync_upgrades_to_step1_draft,
)
from ui.ui_helpers import compute_prelim_sync_state


def test_step4_failure_advisor_prefills_tab1_draft_and_recalcs_step2_to_6():
    info = ProjectInfo()
    info.stairwell.enabled = True
    info.stairwell.waist_mm = 120
    info.stairwell.landing_beam_h_mm = 300
    info.ensure_story_layouts(force_reset=True)

    # Tải trọng truyền xuống móng trước khi nâng kích thước
    lt_before = build_full_load_transfer_report(info)

    # Giả lập Bước 1 đã từng bấm Áp dụng trước đó (snapshot cũ)
    pre_before = calc_preliminary_sizing(info, k_col_eccentricity=1.25)
    old_snap = {el.uid: (int(el.cur_b_mm), int(el.cur_h_mm)) for el in pre_before.detailed_elements}
    fake_state = {
        "prelim_k_ecc": 1.25,
        "last_prelim_k_ecc": 1.25,
        "prelim_draft_selections": dict(old_snap),
        "prelim_applied_snapshot": dict(old_snap),
        "prelim_custom_applied": True,
        "prelim_reset_rev": 0,
        "layout_rev": 0,
        "p1_sw_sync_rev": 0,
        "_visited_steps": {STEPS[0], STEPS[1], STEPS[2], STEPS[3]},
        "_lt_cache_key": "old_lt",
        "_lt_cache_report": lt_before,
        "_p3_solved_sig": "abc",
        "p4_slab_sync_sig": "abc",
        "p4_beam_sync_sig": "abc",
        "p4_col_sync_sig": "abc",
        "p4_fnd_sync_sig": "abc",
        "boq_sync_sig": "abc",
        "nav_step": STEPS[3],
    }

    res = ProjectResults()
    res.slab_results = [{
        "panel_id": "S1", "full_panel_id": "S1-T1", "story_name": info.stories[0].name,
        "lx_m": 4.5, "ly_m": 4.2, "thickness_mm": int(info.preliminary.slab_h_mm),
        "est_deflection_mm": 22.0, "allow_deflection_mm": 18.0, "overall_status": "KHÔNG ĐẠT",
    }]
    bm0 = next(b for b in info.stories[0].beams if b.active)
    bid0 = make_beam_full_id(bm0.label, 0)
    res.beam_results = [{
        "beam_id": bid0, "story_name": info.stories[0].name, "beam_type": bm0.beam_type,
        "b_mm": bm0.b_mm, "h_mm": bm0.h_mm,
        "top_left": {"ok": False, "rebar_label": "KHÔNG ĐẠT"},
        "bot_mid": {"ok": True, "rebar_label": "2Ø16"},
        "top_right": {"ok": True, "rebar_label": "2Ø16"},
        "shear": {"ok": True, "V_max_kN": 40.0, "Qu_capacity_kN": 120.0},
        "torsion": {"ok": True},
        "overall_status": "KHÔNG ĐẠT",
    }]
    col_fail = design_column("C1-A-T1", info.stories[0].name, 3.8, 200, 250, [(950.0, 85.0)], "B25", "CB400-V").to_dict()
    col_fail["axis_label"] = make_column_axis_id(info.grid.x_labels[0], info.grid.y_labels[0])
    col_fail["overall_status"] = "KHÔNG ĐẠT"
    res.column_results = [col_fail]
    res.stair_results = [{
        "stair_id": "THANG-1", "story_name": "Tầng Trệt → Lầu 2",
        "waist_thickness_mm": 120, "landing_beam_h_mm": 300,
        "est_deflection_mm": 19.5, "allow_deflection_mm": 15.0, "overall_status": "KHÔNG ĐẠT",
    }]

    # 1. Thu thập lỗi & người dùng bấm "Xác nhận thay đổi & Chuyển về Tab Thông số đầu vào"
    failed = collect_failed_elements(info, res)
    chosen = {it["uid"]: it["recommended_size"] for it in failed}
    logs = apply_failed_size_upgrades(info, failed, chosen)
    assert len(logs) == 4

    new_draft = sync_upgrades_to_step1_draft(info, fake_state, failed, chosen)
    invalidate_all_design_runs_for_recalc(fake_state, clear_p1_widgets=True)
    redirect_to_step1_input_tab(fake_state)

    # 2. Kiểm tra Thông số đầu vào (Bước 1) đã TỰ ĐIỀN kích thước mới vào draft & nút Áp dụng chuyển ĐỎ
    pre_after = calc_preliminary_sizing(info, k_col_eccentricity=1.25)
    is_synced, n_pending = compute_prelim_sync_state(
        pre_after.detailed_elements,
        fake_state["prelim_draft_selections"],
        fake_state["prelim_applied_snapshot"],
    )
    assert is_synced is False and n_pending >= 3
    beam_el = next(el for el in pre_after.detailed_elements if el.category == "Dầm" and bm0.beam_id in el.uid)
    assert new_draft[beam_el.uid][1] > 400 or new_draft[beam_el.uid][0] > 200
    assert fake_state["nav_step"] == STEPS[0]
    assert fake_state["_p1_force_open_input_tab"] is True
    assert fake_state["prelim_reset_rev"] == 1
    assert fake_state["p1_sw_sync_rev"] == 1

    # 3. Kiểm tra Bước 2 (Tải trọng) & Bước 3..5 đều đã bị hủy cache / đánh dấu STALE
    assert "_lt_cache_key" not in fake_state
    assert "_lt_cache_report" not in fake_state
    assert STEPS[1] not in fake_state["_visited_steps"]
    assert fake_state["_p3_solved_sig"] == STALE_RECALC_SENTINEL
    assert fake_state["p4_beam_sync_sig"] == STALE_RECALC_SENTINEL
    assert fake_state["boq_sync_sig"] == STALE_RECALC_SENTINEL

    # 4. Giả lập người dùng bấm nút ĐỎ "Xác nhận Áp dụng" tại Tab Thông số đầu vào -> Tải trọng Bước 2 phải tăng theo tiết diện mới
    apply_detailed_preliminary_to_project(info, fake_state["prelim_draft_selections"], pre_after)
    lt_after = build_full_load_transfer_report(info)
    assert lt_after.total_source_des_kN > lt_before.total_source_des_kN
