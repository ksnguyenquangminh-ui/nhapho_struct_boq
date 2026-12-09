"""Kiểm thử E2E giao diện Streamlit trọn quy trình 6 bước bằng AppTest (chia 3 ca song song)."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import pytest
from streamlit.testing.v1 import AppTest

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"

from core.analysis.building_analysis import analyze_full_building
from core.analysis.load_transfer import build_full_load_transfer_report
from core.loads.dead_live_load import get_default_finishing_layers
from core.project_profile import WORKSPACE_BRANCH_TOWNHOUSE
from core.workflow_state import (
    AUTO_TEST_HASH_SENTINEL,
    ORDERED_NODES,
    STEP2_SUBTAB_NODES,
    create_default_workflow_state,
    is_node_confirmed,
)
from models.project_model import ProjectInfo
from ui.components.workflow_status import STEPS, _compute_sigs_light


def _ss_get(at: AppTest, key: str, default=None):
    return at.session_state[key] if key in at.session_state else default


def _assert_no_exceptions(at: AppTest, stage: str) -> None:
    if len(at.exception) > 0:
        msgs = [f"{exc.type}: {exc.message}\n{exc.stack_trace}" for exc in at.exception]
        pytest.fail(f"Streamlit exception tại [{stage}]:\n" + "\n---\n".join(msgs))


def _find_button(at: AppTest, key: str):
    for btn in at.button:
        if btn.key == key:
            return btn
    avail = [b.key for b in at.button if b.key]
    pytest.fail(f"Không tìm thấy button key='{key}'. Các button hiện có: {avail}")


def _click_and_run(at: AppTest, key: str, stage: str, timeout: float = 120.0) -> None:
    btn = _find_button(at, key)
    assert not btn.disabled, f"Button '{key}' đang bị khóa (disabled) tại [{stage}]"
    btn.click().run(timeout=timeout)
    _assert_no_exceptions(at, stage)


def _click_by_label_substr(at: AppTest, substr: str, stage: str) -> None:
    for b in at.button:
        if substr in str(getattr(b, "label", "") or ""):
            assert not b.disabled, f"Button label~='{substr}' đang bị khóa tại [{stage}]"
            b.click().run(timeout=120.0)
            _assert_no_exceptions(at, stage)
            return
    avail = [(b.key, getattr(b, "label", "")) for b in at.button]
    pytest.fail(f"Không tìm thấy button chứa nhãn '{substr}' tại [{stage}]. Hiện có: {avail}")


def _make_seeded_workflow_state(
    confirmed_nodes: Iterable[str],
    active_step: str,
    active_p1_subtab: str = "overview_3d",
    active_p2_subtab: str = "slab",
) -> dict:
    wf = create_default_workflow_state()
    for nid in confirmed_nodes:
        wf["committed_hashes"][nid] = AUTO_TEST_HASH_SENTINEL
        wf["dirty_flags"][nid] = False
    wf["active_step"] = active_step
    wf["active_p1_top_tab"] = "inputs"
    wf["active_p1_subtab"] = active_p1_subtab
    wf["active_p2_subtab"] = active_p2_subtab
    return wf


def test_e2e_initial_gate_locks_and_widget_boot() -> None:
    """Khởi động app.py sạch, không exception, khóa đúng các bước chưa mở."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0)
    at.run(timeout=90.0)
    _assert_no_exceptions(at, "boot_home")

    _click_and_run(at, "home_enter_design_btn_0", "enter_design_branch")

    # Tab 'Thông số đầu vào' phải bị khóa trước khi xác nhận Thông tin dự án
    inp_btn = _find_button(at, "p1_top_btn_inp_0")
    assert inp_btn.disabled is True

    # Thanh top-nav: Bước 1 mở, Bước 2..6 bị khóa
    assert _find_button(at, "top_nav_step_0").disabled is False
    for idx in range(1, 6):
        assert _find_button(at, f"top_nav_step_{idx}").disabled is True


def test_e2e_part1_step1_setup_and_apply_to_step2() -> None:
    """Ca song song 1/3: Chạy trọn Bước 1 (Thông tin dự án -> 5 subtab -> Áp dụng Sơ bộ toàn nhà -> mở Bước 2)."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=120.0)
    at.run(timeout=120.0)
    _assert_no_exceptions(at, "part1_init")

    ver = int(_ss_get(at, "project_version", 0))
    _click_and_run(at, f"home_enter_design_btn_{ver}", "enter_design_branch")

    # --- BƯỚC 1: Thông tin dự án ---
    _click_and_run(at, f"p1_btn_confirm_project_info_{ver}", "step1_confirm_project_info")
    assert _find_button(at, f"p1_top_btn_inp_{ver}").disabled is False
    _click_and_run(at, f"p1_btn_next_input_inline_{ver}", "step1_enter_inputs")

    # --- BƯỚC 1: 5 subtab đầu (vẽ thật Cột -> Dầm -> Sàn -> Cầu thang -> Đề xuất Phần ngầm) ---
    for sid in ("col", "beam", "slab", "wall", "stair", "substructure"):
        nid = f"step1_{sid}"
        if sid == "col":
            _click_and_run(at, f"btn_confirm_draw_col_all_{ver}_0", "draw_all_cols")
        elif sid == "beam":
            _click_and_run(at, f"btn_confirm_draw_beam_all_{ver}_0", "draw_all_beams")
        elif sid == "slab":
            for sb in at.selectbox:
                if sb.key == f"p1_story_sel_slab_{ver}":
                    sb.select(0).run(timeout=120.0)
                    _assert_no_exceptions(at, "switch_slab_story0")
                    break
            _click_by_label_substr(at, "Áp", "draw_all_slabs")
        elif sid == "substructure":
            _click_by_label_substr(at, "Đề xuất sơ bộ", "suggest_substructure")
        _click_and_run(at, f"confirm_btn_{nid}", f"confirm_{nid}")
        _click_and_run(at, f"nav_next_{nid}", f"next_{nid}")

    # --- BƯỚC 1: Sơ bộ toàn nhà (step1_overview_3d) -> Bước 2 ---
    _click_and_run(at, f"nhapho_prelim_apply_v2_{ver}", "step1_apply_overview_3d")
    _click_and_run(at, f"ov_next_step2_{ver}", "step1_to_step2")

    wf_store = {"ng_workflow_state": _ss_get(at, "ng_workflow_state")}
    step1_nodes = [n for n in ORDERED_NODES if n.startswith("step1_")]
    assert all(is_node_confirmed(n, store=wf_store) for n in step1_nodes)
    assert _find_button(at, "top_nav_step_1").disabled is False
    assert _ss_get(at, "nav_step") == STEPS[1]


def test_e2e_part2_step2_loads_and_step3_fem_solve() -> None:
    """Ca song song 2/3: Duyệt đủ 6 tab Bước 2 (Tải trọng & Truyền tải) -> Giải FEM thật Bước 3 -> mở Bước 4."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=120.0)
    at.run(timeout=120.0)
    _assert_no_exceptions(at, "part2_init")

    info = ProjectInfo()
    info.ensure_story_layouts()
    step1_nodes = [n for n in ORDERED_NODES if n.startswith("step1_")]
    at.session_state["project_info"] = info
    at.session_state["workspace_branch"] = WORKSPACE_BRANCH_TOWNHOUSE
    at.session_state["nav_step"] = STEPS[1]
    at.session_state["ng_workflow_state"] = _make_seeded_workflow_state(
        step1_nodes, active_step="step2", active_p2_subtab="slab"
    )
    at.run(timeout=120.0)
    _assert_no_exceptions(at, "part2_land_step2")

    ver = int(_ss_get(at, "project_version", 0))

    # --- BƯỚC 2: 5 tab tải trọng con + tab Truyền tải (step2) -> Bước 3 ---
    for sid in ("slab", "wall", "wind", "seismic", "basement"):
        _click_and_run(at, f"p2_conf_btn_{sid}_{ver}", f"step2_confirm_{sid}")
        _click_and_run(at, f"p2_nav_next_{sid}_{ver}", f"step2_next_{sid}")

    _click_and_run(at, f"confirm_btn_step2_{ver}", "step2_confirm_transfer")
    assert _ss_get(at, "_lt_cache_report") is not None
    _click_and_run(at, f"nav_next_step2_{ver}", "step2_to_step3")

    # --- BƯỚC 3: Giải FEM & Xác nhận -> Bước 4 ---
    btn_keys_p3 = {b.key for b in at.button if b.key}
    if "confirm_solve_btn_step3" in btn_keys_p3:
        _click_and_run(at, "confirm_solve_btn_step3", "step3_solve_and_confirm")
    else:
        _click_and_run(at, "confirm_btn_step3", "step3_confirm")

    assert _ss_get(at, "building_analysis") is not None
    assert _ss_get(at, "frame_bundle") is not None
    _click_and_run(at, "nav_next_step3", "step3_to_step4")

    wf_store = {"ng_workflow_state": _ss_get(at, "ng_workflow_state")}
    assert is_node_confirmed("step2", store=wf_store) is True
    assert is_node_confirmed("step3", store=wf_store) is True
    assert _find_button(at, "top_nav_step_3").disabled is False
    assert _ss_get(at, "nav_step") == STEPS[3]


def test_e2e_part3_step4_to_step6_and_revisit() -> None:
    """Ca song song 3/3: Chạy Bước 4 (Cốt thép) -> Bước 5 (BOQ/BBS) -> Bước 6 (Xuất HS) & kiểm tra quay lại không khóa oan."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=120.0)
    at.run(timeout=120.0)
    _assert_no_exceptions(at, "part3_init")

    info = ProjectInfo()
    info.ensure_story_layouts()
    layers = get_default_finishing_layers()
    _, struct_sig = _compute_sigs_light(info, layers)
    lt_report = build_full_load_transfer_report(info, layers)
    res2d = analyze_full_building(info=info, finishing_layers=layers, include_wind=True, use_wall_layout=True)

    pre_nodes = [n for n in ORDERED_NODES if n in ("step1_project_info", "step1_col", "step1_beam", "step1_slab", "step1_wall", "step1_stair", "step1_substructure", "step1_overview_3d", "step2", "step3")]
    pre_nodes += [n for n in STEP2_SUBTAB_NODES if n not in pre_nodes]

    at.session_state["project_info"] = info
    at.session_state["slab_layers"] = layers
    at.session_state["_lt_cache_report"] = lt_report
    at.session_state["building_analysis_2d"] = res2d
    at.session_state["building_analysis"] = res2d
    if res2d.frame_bundles:
        at.session_state["frame_bundle"] = next(iter(res2d.frame_bundles.values()))
    at.session_state["_p3_solved_sig"] = struct_sig
    at.session_state["_p3_solved_2d_sig"] = struct_sig
    at.session_state["_p3_solved_opts"] = (True, True, False)
    at.session_state["_p3_solved_2d_opts"] = (True, True, False)
    at.session_state["_p3_active_mode"] = "2D"
    at.session_state["workspace_branch"] = WORKSPACE_BRANCH_TOWNHOUSE
    at.session_state["nav_step"] = STEPS[3]
    at.session_state["ng_workflow_state"] = _make_seeded_workflow_state(
        pre_nodes, active_step="step4", active_p2_subtab="transfer"
    )
    at.run(timeout=120.0)
    _assert_no_exceptions(at, "part3_land_step4")

    # --- BƯỚC 4: Thiết kế Cốt thép & Xác nhận -> Bước 5 ---
    btn_keys_p4 = {b.key for b in at.button if b.key}
    if "confirm_run_btn_step4" in btn_keys_p4:
        _click_and_run(at, "confirm_run_btn_step4", "step4_run_and_confirm")
    else:
        _click_and_run(at, "confirm_btn_step4", "step4_confirm")

    results = _ss_get(at, "results")
    assert results is not None
    assert len(results.slab_results) > 0
    assert len(results.beam_results) > 0
    assert len(results.column_results) > 0
    assert len(results.foundation_results) > 0
    _click_and_run(at, "nav_next_step4", "step4_to_step5")

    # --- BƯỚC 5: Bóc tách BOQ & Xác nhận -> Bước 6 ---
    btn_keys_p5 = {b.key for b in at.button if b.key}
    if "confirm_run_btn_step5" in btn_keys_p5:
        _click_and_run(at, "confirm_run_btn_step5", "step5_run_and_confirm")
    else:
        _click_and_run(at, "confirm_btn_step5", "step5_confirm")

    boq_report = _ss_get(at, "boq_report")
    assert boq_report is not None
    results_p5 = _ss_get(at, "results")
    assert results_p5.boq_summary.total_concrete_m3 > 0
    assert results_p5.boq_summary.total_rebar_kg > 0
    _click_and_run(at, "nav_next_step5", "step5_to_step6")

    # --- BƯỚC 6: Xuất Hồ sơ & Chốt hoàn tất ---
    _click_and_run(at, "confirm_btn_step6", "step6_confirm_final")

    wf_store = {"ng_workflow_state": _ss_get(at, "ng_workflow_state")}
    unconfirmed = [nid for nid in ORDERED_NODES if not is_node_confirmed(nid, store=wf_store)]
    assert unconfirmed == [], f"Vẫn còn node chưa confirmed sau E2E 6 bước: {unconfirmed}"

    # --- KIỂM TRA QUAY LẠI BƯỚC CŨ (REVISIT) KHÔNG BỊ KHÓA OAN ---
    _click_and_run(at, "top_nav_step_0", "revisit_step1")
    for idx in range(6):
        assert _find_button(at, f"top_nav_step_{idx}").disabled is False, (
            f"Bước {idx + 1} bị khóa oan khi quay lại Bước 1 mà chưa sửa thông số"
        )

    _click_and_run(at, "top_nav_step_2", "revisit_step3")
    assert _ss_get(at, "building_analysis") is not None

    _click_and_run(at, "top_nav_step_5", "revisit_step6")
    wf_store_after = {"ng_workflow_state": _ss_get(at, "ng_workflow_state")}
    assert is_node_confirmed("step6", store=wf_store_after) is True


def test_e2e_dirty_detection_on_project_info_edit() -> None:
    """Sửa thông số ở Bước 1 sau khi đã xác nhận phải đánh dấu dirty và khóa Bước 2."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0)
    at.run(timeout=90.0)
    _assert_no_exceptions(at, "dirty_boot")

    ver = int(_ss_get(at, "project_version", 0))
    _click_and_run(at, f"home_enter_design_btn_{ver}", "dirty_enter_design_branch")
    _click_and_run(at, f"p1_btn_confirm_project_info_{ver}", "dirty_confirm_p1")
    assert _find_button(at, f"p1_top_btn_inp_{ver}").disabled is False

    x_input = None
    for ti in at.text_input:
        if ti.key == f"grid_x_{ver}":
            x_input = ti
            break
    assert x_input is not None, f"Không tìm thấy text_input key='grid_x_{ver}'"

    x_input.set_value("5.0").run(timeout=90.0)
    _assert_no_exceptions(at, "dirty_edit_grid_x")

    assert _find_button(at, f"p1_top_btn_inp_{ver}").disabled is True
    wf_store = {"ng_workflow_state": _ss_get(at, "ng_workflow_state")}
    assert is_node_confirmed("step1_project_info", store=wf_store) is False
