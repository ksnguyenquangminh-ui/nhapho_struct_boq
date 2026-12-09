"""Kiểm thử Phase 6: Đồng bộ substructure_v2 & Sàn Tầng 1 vào BOQ + Khóa tuần tự Bước 4 -> 5 -> 6."""

from core.boq import BOQSettings, get_ground_slab_boq_details, get_substructure_boq_details
from core.boq.concrete_boq import calc_concrete_boq
from core.boq.formwork_boq import calc_formwork_boq
from core.boq.rebar_boq import calc_rebar_boq
from core.workflow_state import (
    commit_node,
    create_default_workflow_state,
    evaluate_node_status,
    is_node_confirmed,
    is_step_unlocked,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from models.substructure_model import get_or_sync_substructure_config, save_substructure_config
from ui.components.p1_ground_slab import GROUND_SLAB_SYSTEM_OPTIONS, get_or_sync_ground_slab


def test_boq_syncs_substructure_v2_and_dedup_when_neck_zero():
    info = ProjectInfo()
    res = ProjectResults()
    cfg_boq = BOQSettings()

    # Trường hợp 1: H_cổ = 1.0m, GM chỉ phương X (300x500), ĐK đủ 2 phương (200x350)
    info.soil.foundation_neck_height_m = 1.0
    sub_cfg = get_or_sync_substructure_config(info)
    sub_cfg.tie_direction_mode = "X"
    for tp in sub_cfg.tie_pairs:
        tp.enabled = (tp.axis_dir == "X")
        tp.b_mm, tp.h_mm = 300, 500
    for pb in sub_cfg.plinth_beams:
        pb.enabled = True
        pb.b_mm, pb.h_mm = 200, 350
    save_substructure_config(info, sub_cfg)

    d1 = get_substructure_boq_details(info, [])
    assert d1["has_v2"] is True
    assert d1["tie"]["count"] == 5 and d1["plinth"]["count"] == 13
    assert d1["suppressed_plinth_count"] == 0

    c_items_1, _ = calc_concrete_boq(info, res, cfg_boq)
    fw_items_1 = calc_formwork_boq(info, res, cfg_boq)
    rb_items_1, *_ = calc_rebar_boq(info, res, cfg_boq)

    assert any("Giằng móng" in it.element_name for it in c_items_1)
    assert any("Đà kiềng" in it.element_name for it in c_items_1)
    assert any("Giằng móng" in it.element_name for it in fw_items_1)
    assert any("Đà kiềng" in it.element_name for it in fw_items_1)
    assert any("Giằng móng" in it.element_name for it in rb_items_1)
    assert any("Đà kiềng" in it.element_name for it in rb_items_1)

    # Trường hợp 2: H_cổ = 0.0m -> tự khử trùng 5 đoạn ĐK phương X -> tổng BT & VK ĐK phải giảm
    info.soil.foundation_neck_height_m = 0.0
    d0 = get_substructure_boq_details(info, [])
    assert d0["same_elevation"] is True
    assert d0["plinth"]["count"] == 8
    assert d0["suppressed_plinth_count"] == 5
    assert d0["plinth"]["concrete_m3"] < d1["plinth"]["concrete_m3"]
    assert d0["plinth"]["formwork_m2"] < d1["plinth"]["formwork_m2"]


def test_boq_syncs_ground_floor_slab_three_modes():
    info = ProjectInfo()
    res = ProjectResults()
    cfg_boq = BOQSettings()
    gcfg = get_or_sync_ground_slab(info)

    # Mode 0: Sàn BTCT trên đà kiềng (chịu lực) -> có BT + VK đáy + Thép 2 lớp
    gcfg["system"] = GROUND_SLAB_SYSTEM_OPTIONS[0]
    gs0 = get_ground_slab_boq_details(info)
    assert gs0["has_concrete"] is True and gs0["is_structural"] is True and gs0["formwork_m2"] > 0
    c0, _ = calc_concrete_boq(info, res, cfg_boq)
    f0 = calc_formwork_boq(info, res, cfg_boq)
    r0, *_ = calc_rebar_boq(info, res, cfg_boq)
    assert any("Sàn Tầng 1" in it.element_name for it in c0)
    assert any("Sàn Tầng 1" in it.element_name for it in f0)
    assert any("Sàn Tầng 1" in it.element_name for it in r0)

    # Mode 1: Sàn nền BTCT cấu tạo trên nền đầm chặt -> có BT + Thép 1 lớp, KHÔNG có ván khuôn đáy
    gcfg["system"] = GROUND_SLAB_SYSTEM_OPTIONS[1]
    gs1 = get_ground_slab_boq_details(info)
    assert gs1["has_concrete"] is True and gs1["formwork_m2"] == 0.0
    f1 = calc_formwork_boq(info, res, cfg_boq)
    assert not any("Sàn Tầng 1" in it.element_name for it in f1)

    # Mode 2: Nền lát trên đất đầm chặt -> 0 BT, 0 VK, 0 Thép
    gcfg["system"] = GROUND_SLAB_SYSTEM_OPTIONS[2]
    gs2 = get_ground_slab_boq_details(info)
    assert gs2["has_concrete"] is False and gs2["concrete_m3"] == 0.0
    c2, _ = calc_concrete_boq(info, res, cfg_boq)
    assert not any("Sàn Tầng 1" in it.element_name for it in c2)


def test_full_six_step_workflow_gates_and_cascade_invalidation():
    store = {"ng_workflow_state": create_default_workflow_state()}
    for nid in [
        "step1_project_info", "step1_col", "step1_beam", "step1_slab", "step1_wall",
        "step1_stair", "step1_substructure", "step1_overview_3d",
        "step2", "step3",
    ]:
        commit_node(nid, {"v": 1}, store=store, invalidate_downstream=False)

    assert is_step_unlocked("step4", store=store) is True
    assert is_step_unlocked("step5", store=store) is False
    assert is_step_unlocked("step6", store=store) is False

    # Xác nhận Bước 4 -> mở Bước 5
    commit_node("step4", {"sig": "s4_v1"}, store=store, invalidate_downstream=True)
    assert is_step_unlocked("step5", store=store) is True
    assert is_step_unlocked("step6", store=store) is False

    # Xác nhận Bước 5 -> mở Bước 6
    commit_node("step5", {"boq_sig": "b5_v1"}, store=store, invalidate_downstream=True)
    assert is_step_unlocked("step6", store=store) is True

    # Xác nhận Bước 6 -> hoàn tất 6/6 bước
    commit_node("step6", {"exp_sig": "e6_v1"}, store=store, invalidate_downstream=False)
    assert is_node_confirmed("step6", store=store) is True

    # Quay về sửa Bước 4 -> tự động đánh dấu dirty & khóa lại Bước 5, Bước 6
    assert evaluate_node_status("step4", {"sig": "s4_v2"}, store=store) == "dirty"
    commit_node("step4", {"sig": "s4_v2"}, store=store, invalidate_downstream=True)
    assert is_node_confirmed("step5", store=store) is False
    assert is_node_confirmed("step6", store=store) is False
    assert is_step_unlocked("step6", store=store) is False
