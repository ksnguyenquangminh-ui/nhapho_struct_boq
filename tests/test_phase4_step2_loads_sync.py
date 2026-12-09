"""Kiểm thử Phase 4: Đồng bộ Bước 2 (Tải Trọng) với Phần ngầm, Sàn Tầng 1, Tường T1 & Dirty Check."""

from core.analysis.load_transfer import build_full_load_transfer_report
from core.loads.dead_live_load import get_default_finishing_layers
from core.workflow_state import (
    commit_node,
    create_default_workflow_state,
    evaluate_node_status,
    is_step_unlocked,
)
from models.project_model import ProjectInfo
from models.substructure_model import get_or_sync_substructure_config, save_substructure_config
from ui.components.p1_ground_slab import GROUND_SLAB_SYSTEM_OPTIONS, get_or_sync_ground_slab
from ui.components.p2_ground_loads import (
    apply_default_t1_wall_preset,
    build_step2_payload,
    compute_substructure_nodal_loads,
)


def test_load_transfer_balance_with_substructure_and_ground_slab():
    info = ProjectInfo()
    info.soil.foundation_neck_height_m = 1.0
    cfg = get_or_sync_substructure_config(info)
    cfg.tie_direction_mode = "X"
    for tp in cfg.tie_pairs:
        tp.enabled = (tp.axis_dir == "X")
    save_substructure_config(info, cfg)

    # 1. Bật Sàn Tầng 1 chịu lực + Tường T1 mẫu chuẩn
    gcfg = get_or_sync_ground_slab(info)
    gcfg["system"] = GROUND_SLAB_SYSTEM_OPTIONS[0]
    gcfg["transfer_to_foundation"] = True
    apply_default_t1_wall_preset(info, clear_all=False)

    layers = get_default_finishing_layers()
    rep = build_full_load_transfer_report(info, finishing_layers=layers)

    assert rep.balance_ok, f"Sai số bảo toàn tải: std={rep.balance_err_std_kN}, des={rep.balance_err_des_kN}"
    assert "BT cổ móng, GM & đà kiềng" in rep.source_totals_des_kN
    assert "Tường Tầng 1 (trên ĐK/GM)" in rep.source_totals_des_kN
    assert "Sàn Tầng 1 (chịu lực trên ĐK)" in rep.source_totals_des_kN

    # 2. Đổi Sàn Tầng 1 sang nền lát trên đất -> tải Sàn T1 truyền móng về 0 nhưng vẫn bảo toàn 100%
    gcfg["system"] = GROUND_SLAB_SYSTEM_OPTIONS[2]
    rep_soil = build_full_load_transfer_report(info, finishing_layers=layers)
    assert rep_soil.balance_ok
    assert "Sàn Tầng 1 (chịu lực trên ĐK)" not in rep_soil.source_totals_des_kN
    assert rep_soil.total_at_foundations_des_kN < rep.total_at_foundations_des_kN


def test_substructure_wall_dedup_when_neck_zero():
    info = ProjectInfo()
    info.soil.foundation_neck_height_m = 0.0
    cfg = get_or_sync_substructure_config(info)
    cfg.tie_direction_mode = "X"
    for tp in cfg.tie_pairs:
        tp.enabled = (tp.axis_dir == "X")
    save_substructure_config(info, cfg)

    apply_default_t1_wall_preset(info, clear_all=False)
    sub_ld = compute_substructure_nodal_loads(info, get_default_finishing_layers(), gamma_n=1.0)
    assert sub_ld["same_elevation"] is True
    assert sub_ld["tot_t1_wall_des"] > 0.0
    rep = build_full_load_transfer_report(info, finishing_layers=get_default_finishing_layers())
    assert rep.balance_ok


def test_step2_dirty_check_and_step3_gate():
    info = ProjectInfo()
    layers = get_default_finishing_layers()
    store = {"ng_workflow_state": create_default_workflow_state()}

    # Mở khóa xong Bước 1
    for nid in [
        "step1_project_info", "step1_col", "step1_beam", "step1_slab", "step1_wall",
        "step1_stair", "step1_substructure", "step1_overview_3d",
    ]:
        commit_node(nid, {"ok": True}, store=store, invalidate_downstream=False)

    assert is_step_unlocked("step2", store=store) is True
    assert is_step_unlocked("step3", store=store) is False

    # Xác nhận Bước 2 -> Mở khóa Bước 3
    p1 = build_step2_payload(info, layers)
    assert evaluate_node_status("step2", p1, store=store) == "unconfirmed"
    commit_node("step2", p1, store=store, invalidate_downstream=True)
    assert evaluate_node_status("step2", p1, store=store) == "confirmed"
    assert is_step_unlocked("step3", store=store) is True

    # Sửa tường T1 trên ĐK -> Bước 2 tự chuyển 'dirty'
    apply_default_t1_wall_preset(info, clear_all=False)
    p2 = build_step2_payload(info, layers)
    assert evaluate_node_status("step2", p2, store=store) == "dirty"
