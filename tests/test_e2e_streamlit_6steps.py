"""Ki?m th? E2E giao di?n Streamlit tr?n quy tr?nh 6 b??c b?ng AppTest."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"

from core.workflow_state import ORDERED_NODES, is_node_confirmed


def _ss_get(at: AppTest, key: str, default=None):
    return at.session_state[key] if key in at.session_state else default


def _assert_no_exceptions(at: AppTest, stage: str) -> None:
    if len(at.exception) > 0:
        msgs = [f"{exc.type}: {exc.message}\n{exc.stack_trace}" for exc in at.exception]
        pytest.fail(f"Streamlit exception t?i [{stage}]:\n" + "\n---\n".join(msgs))


def _find_button(at: AppTest, key: str):
    for btn in at.button:
        if btn.key == key:
            return btn
    avail = [b.key for b in at.button if b.key]
    pytest.fail(f"Kh?ng t?m th?y button key='{key}'. C?c button hi?n c?: {avail}")


def _click_and_run(at: AppTest, key: str, stage: str, timeout: float = 120.0) -> None:
    btn = _find_button(at, key)
    assert not btn.disabled, f"Button '{key}' ?ang b? kh?a (disabled) t?i [{stage}]"
    btn.click().run(timeout=timeout)
    _assert_no_exceptions(at, stage)


def test_e2e_initial_gate_locks_and_widget_boot() -> None:
    """Kh?i ??ng app.py s?ch, kh?ng exception, kh?a ??ng c?c b??c ch?a m?."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0)
    at.run(timeout=90.0)
    _assert_no_exceptions(at, "boot_home")

    _click_and_run(at, "home_enter_design_btn_0", "enter_design_branch")

    # Tab 'Th?ng s? ??u v?o' ph?i b? kh?a tr??c khi x?c nh?n Th?ng tin d? ?n
    inp_btn = _find_button(at, "p1_top_btn_inp_0")
    assert inp_btn.disabled is True

    # Thanh top-nav: B??c 1 m?, B??c 2..6 b? kh?a
    assert _find_button(at, "top_nav_step_0").disabled is False
    for idx in range(1, 6):
        assert _find_button(at, f"top_nav_step_{idx}").disabled is True


def test_e2e_full_6_steps_workflow_and_revisit() -> None:
    """Ch?y xuy?n su?t B??c 1 -> B??c 6 b?ng thao t?c click th?t tr?n AppTest."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=120.0)
    at.run(timeout=120.0)
    _assert_no_exceptions(at, "init")

    ver = int(_ss_get(at, "project_version", 0))
    _click_and_run(at, f"home_enter_design_btn_{ver}", "enter_design_branch")

    # --- B??C 1: Th?ng tin d? ?n ---
    _click_and_run(at, f"p1_btn_confirm_project_info_{ver}", "step1_confirm_project_info")
    assert _find_button(at, f"p1_top_btn_inp_{ver}").disabled is False
    _click_and_run(at, f"p1_btn_next_input_inline_{ver}", "step1_enter_inputs")

    def _click_by_label_substr(substr: str, stage: str) -> None:
        for b in at.button:
            if substr in str(getattr(b, "label", "") or ""):
                assert not b.disabled, f"Button label~='{substr}' đang bị khóa tại [{stage}]"
                b.click().run(timeout=120.0)
                _assert_no_exceptions(at, stage)
                return
        avail = [(b.key, getattr(b, "label", "")) for b in at.button]
        pytest.fail(f"Không tìm thấy button chứa nhãn '{substr}' tại [{stage}]. Hiện có: {avail}")

    # --- BƯỚC 1: 5 subtab đầu (vẽ thật Cột -> Dầm -> Sàn -> Cầu thang -> Đề xuất Phần ngầm) ---
    for sid in ("col", "beam", "slab", "stair", "substructure"):
        nid = f"step1_{sid}"
        if sid == "col":
            _click_and_run(at, f"btn_confirm_draw_col_all_{ver}_0", "draw_all_cols")
        elif sid == "beam":
            _click_and_run(at, f"btn_confirm_draw_beam_all_{ver}_0", "draw_all_beams")
        elif sid == "slab":
            # Mặc định Tab Sàn đang mở Sàn Tầng 1 (-1) -> chọn Tầng 2 (0) để bấm vẽ toàn bộ sàn
            for sb in at.selectbox:
                if sb.key == f"p1_story_sel_slab_{ver}":
                    sb.select(0).run(timeout=120.0)
                    _assert_no_exceptions(at, "switch_slab_story0")
                    break
            _click_by_label_substr("Áp", "draw_all_slabs")
        elif sid == "substructure":
            _click_by_label_substr("Đề xuất sơ bộ", "suggest_substructure")
        _click_and_run(at, f"confirm_btn_{nid}", f"confirm_{nid}")
        _click_and_run(at, f"nav_next_{nid}", f"next_{nid}")

    # --- B??C 1: S? b? to?n nh? (step1_overview_3d) -> B??c 2 ---
    _click_and_run(at, f"nhapho_prelim_apply_v2_{ver}", "step1_apply_overview_3d")
    _click_and_run(at, f"ov_next_step2_{ver}", "step1_to_step2")

    # --- B??C 2: 3 tab t?i tr?ng con + tab Truy?n t?i (step2) -> B??c 3 ---
    for sid in ("slab", "wall", "wind", "seismic", "basement"):
        _click_and_run(at, f"p2_conf_btn_{sid}_{ver}", f"step2_confirm_{sid}")
        _click_and_run(at, f"p2_nav_next_{sid}_{ver}", f"step2_next_{sid}")

    _click_and_run(at, f"confirm_btn_step2_{ver}", "step2_confirm_transfer")
    assert _ss_get(at, "_lt_cache_report") is not None
    _click_and_run(at, f"nav_next_step2_{ver}", "step2_to_step3")

    # --- B??C 3: Gi?i FEM & X?c nh?n -> B??c 4 ---
    btn_keys_p3 = {b.key for b in at.button if b.key}
    if "confirm_solve_btn_step3" in btn_keys_p3:
        _click_and_run(at, "confirm_solve_btn_step3", "step3_solve_and_confirm")
    else:
        _click_and_run(at, "confirm_btn_step3", "step3_confirm")

    assert _ss_get(at, "building_analysis") is not None
    assert _ss_get(at, "frame_bundle") is not None
    _click_and_run(at, "nav_next_step3", "step3_to_step4")

    # --- B??C 4: Thi?t k? C?t th?p & X?c nh?n -> B??c 5 ---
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

    # --- B??C 5: B?c t?ch BOQ & X?c nh?n -> B??c 6 ---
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

    # --- B??C 6: Xu?t H? s? & Ch?t ho?n t?t ---
    _click_and_run(at, "confirm_btn_step6", "step6_confirm_final")

    # X?c nh?n to?n b? 12 node trong ORDERED_NODES ??u confirmed
    wf_store = {"ng_workflow_state": _ss_get(at, "ng_workflow_state")}
    unconfirmed = [nid for nid in ORDERED_NODES if not is_node_confirmed(nid, store=wf_store)]
    assert unconfirmed == [], f"V?n c?n node ch?a confirmed sau E2E 6 b??c: {unconfirmed}"

    # --- KI?M TRA QUAY L?I B??C C? (REVISIT) KH?NG B? KH?A OAN ---
    _click_and_run(at, "top_nav_step_0", "revisit_step1")
    for idx in range(6):
        assert _find_button(at, f"top_nav_step_{idx}").disabled is False, (
            f"B??c {idx + 1} b? kh?a oan khi quay l?i B??c 1 m? ch?a s?a th?ng s?"
        )

    _click_and_run(at, "top_nav_step_2", "revisit_step3")
    assert _ss_get(at, "building_analysis") is not None

    _click_and_run(at, "top_nav_step_5", "revisit_step6")
    wf_store_after = {"ng_workflow_state": _ss_get(at, "ng_workflow_state")}
    assert is_node_confirmed("step6", store=wf_store_after) is True


def test_e2e_dirty_detection_on_project_info_edit() -> None:
    """S?a th?ng s? ? B??c 1 sau khi ?? x?c nh?n ph?i ??nh d?u dirty v? kh?a B??c 2."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0)
    at.run(timeout=90.0)
    _assert_no_exceptions(at, "dirty_boot")

    ver = int(_ss_get(at, "project_version", 0))
    _click_and_run(at, f"home_enter_design_btn_{ver}", "dirty_enter_design_branch")
    _click_and_run(at, f"p1_btn_confirm_project_info_{ver}", "dirty_confirm_p1")
    assert _find_button(at, f"p1_top_btn_inp_{ver}").disabled is False

    # Thay ??i nh?p X ?? t?o thay ??i h?nh h?c th?t
    x_input = None
    for ti in at.text_input:
        if ti.key == f"grid_x_{ver}":
            x_input = ti
            break
    assert x_input is not None, f"Kh?ng t?m th?y text_input key='grid_x_{ver}'"

    x_input.set_value("5.0").run(timeout=90.0)
    _assert_no_exceptions(at, "dirty_edit_grid_x")

    # Sau khi ??i nh?p X m? ch?a x?c nh?n l?i -> tab Th?ng s? ??u v?o ph?i kh?a l?i
    assert _find_button(at, f"p1_top_btn_inp_{ver}").disabled is True
    wf_store = {"ng_workflow_state": _ss_get(at, "ng_workflow_state")}
    assert is_node_confirmed("step1_project_info", store=wf_store) is False
