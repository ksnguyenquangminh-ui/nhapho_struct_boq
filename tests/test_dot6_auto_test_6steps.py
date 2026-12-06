"""Kiểm thử E2E Chế độ Test tự động 6 bước & Nút Tắt Test / Trở về ban đầu (Đợt 6.6)."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"


def _find_btn(at: AppTest, key: str):
    for b in at.button:
        if b.key == key:
            return b
    pytest.fail(f"Không tìm thấy nút '{key}'. Hiện có: {[b.key for b in at.button if b.key]}")


def _assert_clean(at: AppTest, stage: str) -> None:
    if len(at.exception) > 0:
        msgs = [f"{e.type}: {e.message}\n{e.stack_trace}" for e in at.exception]
        pytest.fail(f"Exception tại [{stage}]:\n" + "\n---\n".join(msgs))


def test_dot6_auto_test_6steps_run_browse_and_clean_reset() -> None:
    """Nhấn Chạy Test tự động 6 bước -> mở khóa đủ 6 bước có kết quả thật -> bấm Tắt Test trở về sạch Bước 1."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=180.0)
    at.run(timeout=180.0)
    _assert_clean(at, "boot")

    # Đợt 48B: Mở ứng dụng vào Hồ sơ Dự án Chung -> chọn Nhánh Thiết kế Khép kín (7 Bước)
    _find_btn(at, "home_enter_design_btn_0").click().run(timeout=180.0)
    _assert_clean(at, "enter_design_branch")

    assert _find_btn(at, "top_nav_step_1").disabled is True
    assert not (at.session_state["_auto_test_mode"] if "_auto_test_mode" in at.session_state else False)

    _find_btn(at, "sb_btn_run_auto_test").click().run(timeout=180.0)
    _assert_clean(at, "after_run_auto_test")

    assert at.session_state["_auto_test_mode"] is True
    assert at.session_state["building_analysis"] is not None
    assert at.session_state["building_analysis_2d"] is not None
    assert at.session_state["building_analysis_3d"] is not None
    assert at.session_state["boq_report"] is not None
    res = at.session_state["results"]
    assert len(res.slab_results) > 0 and len(res.beam_results) > 0
    assert len(res.column_results) > 0 and len(res.foundation_results) > 0

    for idx in range(6):
        assert _find_btn(at, f"top_nav_step_{idx}").disabled is False

    _find_btn(at, "top_nav_step_2").click().run(timeout=120.0)
    _assert_clean(at, "browse_step3")
    assert _find_btn(at, "top_nav_step_5").disabled is False

    _find_btn(at, "top_nav_step_4").click().run(timeout=120.0)
    _assert_clean(at, "browse_step5")

    _find_btn(at, "sb_btn_exit_auto_test").click().run(timeout=120.0)
    _assert_clean(at, "after_exit_auto_test")

    assert not (at.session_state["_auto_test_mode"] if "_auto_test_mode" in at.session_state else False)
    assert ("building_analysis" not in at.session_state) or (at.session_state["building_analysis"] is None)
    assert ("boq_report" not in at.session_state) or (at.session_state["boq_report"] is None)
    res_clean = at.session_state["results"]
    assert len(res_clean.beam_results) == 0 and len(res_clean.column_results) == 0
    for idx in range(1, 6):
        assert _find_btn(at, f"top_nav_step_{idx}").disabled is True
