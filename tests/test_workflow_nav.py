"""Kiểm thử trạng thái đồng bộ & dẫn hướng quy trình 6 bước trong ui/components/sidebar.py."""

from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.components.sidebar import STEPS, STEP_SHORT_LABELS, _compute_sigs_light, get_workflow_step_statuses


def test_workflow_step_statuses_progression_and_stale_detection():
    assert len(STEPS) == 7 and len(STEP_SHORT_LABELS) == 7
    assert STEPS[6] == "Quản Lý & Nghiệm Thu"
    info = ProjectInfo()
    info.ensure_story_layouts()
    results = ProjectResults()
    state = {"project_info": info, "results": results, "slab_layers": []}

    # Trạng thái ban đầu: Bước 1 sẵn sàng, Bước 3-6 chưa chạy
    st0 = get_workflow_step_statuses(state)
    assert st0[STEPS[0]]["code"] == "done"
    assert st0[STEPS[2]]["code"] == "pending"
    assert st0[STEPS[3]]["code"] == "pending"
    assert st0[STEPS[4]]["code"] == "pending"

    # Sau khi giải Bước 3 khớp chữ ký kết cấu
    m_sig, s_sig = _compute_sigs_light(info, [])
    state["building_analysis"] = object()
    state["_p3_solved_sig"] = s_sig
    st1 = get_workflow_step_statuses(state)
    assert st1[STEPS[2]]["code"] == "done"
    assert st1[STEPS[1]]["code"] == "done"

    # Đổi tên công trình (hành chính) -> Bước 3 vẫn đồng bộ, không báo stale nhầm
    info.project_name = "Nhà phố kiểm thử đổi tên"
    st_rename = get_workflow_step_statuses(state)
    assert st_rename[STEPS[2]]["code"] == "done"

    # Đổi chiều cao tầng (thay đổi kết cấu) -> Bước 3 lập tức chuyển sang stale (⚠️)
    info.stories[0].height_m = 4.2
    st_stale = get_workflow_step_statuses(state)
    assert st_stale[STEPS[2]]["code"] == "stale"
    assert st_stale[STEPS[2]]["icon"] == "⚠️"
