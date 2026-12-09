"""tests/test_phase1_workflow_state.py"""

from core.workflow_state import (
    commit_node,
    evaluate_node_status,
    get_workflow_state,
    is_node_unlocked,
    is_p1_subtab_unlocked,
    is_p1_top_tab_unlocked,
    is_step_unlocked,
    push_design_failure_to_step1,
)


def test_sequential_lock_and_red_green_dirty_cycle():
    store = {}

    # 1. Ban đầu: chỉ Bước 1 / Thông tin dự án mở; Thông số đầu vào và Bước 2 bị khóa
    assert is_step_unlocked("step1", store=store) is True
    assert is_p1_top_tab_unlocked("inputs", store=store) is False
    assert is_step_unlocked("step2", store=store) is False

    # 2. Chưa nhấn xác nhận -> unconfirmed (Đỏ)
    p1_data = {"project_name": "Nhà phố 4 tầng", "num_floors": 4, "neck_h": 1.2}
    assert evaluate_node_status("step1_project_info", p1_data, store=store) == "unconfirmed"

    # 3. Nhấn xác nhận -> confirmed (Xanh) -> mở khóa Thông số đầu vào & subtab Cột
    sync_called = []
    commit_node(
        "step1_project_info",
        p1_data,
        on_sync=lambda: sync_called.append(True),
        store=store,
    )
    assert sync_called == [True]
    assert evaluate_node_status("step1_project_info", p1_data, store=store) == "confirmed"
    assert is_p1_top_tab_unlocked("inputs", store=store) is True
    assert is_p1_subtab_unlocked("col", store=store) is True
    assert is_p1_subtab_unlocked("beam", store=store) is False  # Chưa xác nhận Cột nên Dầm vẫn khóa

    # 4. Người dùng sửa lại chiều cao cổ cột -> chuyển trạng thái dirty (Cảnh báo + Đỏ) và khóa lại tab sau
    p1_data_edited = {"project_name": "Nhà phố 4 tầng", "num_floors": 4, "neck_h": 0.0}
    assert evaluate_node_status("step1_project_info", p1_data_edited, store=store) == "dirty"
    assert is_p1_top_tab_unlocked("inputs", store=store) is False


def test_complete_step1_and_step4_feedback_loop():
    store = {}

    # Đi tuần tự hết Bước 1 -> mở khóa Bước 2
    nodes_step1 = [
        ("step1_project_info", {"floors": 3}),
        ("step1_col", {"col": "200x300"}),
        ("step1_beam", {"beam": "200x350"}),
        ("step1_slab", {"slab": 120}),
        ("step1_wall", {"wall": 200}),
        ("step1_stair", {"stair": 120}),
        ("step1_substructure", {"tie": "X+Y"}),
        ("step1_overview_3d", {"applied": True}),
    ]
    for nid, payload in nodes_step1:
        assert is_node_unlocked(nid, store=store) is True
        commit_node(nid, payload, store=store)

    assert is_step_unlocked("step2", store=store) is True
    assert is_step_unlocked("step3", store=store) is False

    # Đi tiếp Bước 2, 3, 4
    commit_node("step2", {"wind": True}, store=store)
    commit_node("step3", {"fem_ok": True}, store=store)
    assert is_step_unlocked("step4", store=store) is True

    # Giả lập Bước 4 phát hiện Dầm không đạt -> đẩy về đúng tab Dầm của Bước 1
    push_design_failure_to_step1(
        alerts=[{"element": "D2-T2", "issue": "Vượt hàm lượng thép tối đa", "suggestion": "Tăng lên 200x400"}],
        target_subtab="beam",
        store=store,
    )
    st = get_workflow_state(store)
    assert st["active_step"] == "step1"
    assert st["active_p1_top_tab"] == "inputs"
    assert st["active_p1_subtab"] == "beam"
    assert len(st["design_feedback_alerts"]) == 1
    # Bước 2 bị khóa lại cho đến khi áp dụng lại ở Sơ bộ toàn nhà
    assert is_step_unlocked("step2", store=store) is False
