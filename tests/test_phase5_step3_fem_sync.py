"""Kiểm thử Phase 5: Đồng bộ substructure_v2 & Tường/Sàn T1 vào FEM Bước 3 + Khóa Bước 3 -> Bước 4."""

from core.analysis.building_analysis import analyze_full_building
from core.analysis.verification import verify_global_equilibrium_all_combos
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
from ui.components.p2_ground_loads import apply_default_t1_wall_preset


def test_fem_syncs_substructure_v2_dims_walls_and_ground_slab():
    info = ProjectInfo()
    info.soil.foundation_neck_height_m = 1.0
    layers = get_default_finishing_layers()

    # Cấu hình substructure_v2: đổi tiết diện ĐK lên 250x450 và tắt 1 đoạn ĐK đầu tiên
    cfg = get_or_sync_substructure_config(info)
    for pb in cfg.plinth_beams:
        pb.b_mm = 250
        pb.h_mm = 450
        pb.enabled = True
    cfg.plinth_beams[0].enabled = False
    save_substructure_config(info, cfg)

    # 1. Chưa có tường T1 & Sàn T1 tựa đất (không chịu lực)
    gcfg = get_or_sync_ground_slab(info)
    gcfg["system"] = GROUND_SLAB_SYSTEM_OPTIONS[2]
    apply_default_t1_wall_preset(info, clear_all=True)

    res_base = analyze_full_building(info, finishing_layers=layers, include_wind=True, use_wall_layout=True)
    assert len(res_base.all_tie_beam_envelopes) == len(cfg.plinth_beams) - 1
    assert all(b.b_mm == 250 and b.h_mm == 450 for b in res_base.all_tie_beam_envelopes)

    # Kiểm chứng cân bằng tĩnh học toàn bộ các khung
    for f_key, bundle in res_base.frame_bundles.items():
        eq_rows = verify_global_equilibrium_all_combos(bundle)
        assert eq_rows and all(r.ok for r in eq_rows), f"Mất cân bằng tĩnh học tại {f_key}"

    max_v_base = max(b.V_max_kN for b in res_base.all_tie_beam_envelopes)

    # 2. Bật Sàn T1 chịu lực + Tường T1 mẫu chuẩn -> lực cắt & mô-men Đà kiềng tăng rõ rệt, vẫn cân bằng 100%
    gcfg["system"] = GROUND_SLAB_SYSTEM_OPTIONS[0]
    gcfg["transfer_to_foundation"] = True
    apply_default_t1_wall_preset(info, clear_all=False)

    res_loaded = analyze_full_building(info, finishing_layers=layers, include_wind=True, use_wall_layout=True)
    max_v_loaded = max(b.V_max_kN for b in res_loaded.all_tie_beam_envelopes)
    assert max_v_loaded > max_v_base + 5.0, f"Tải tường/sàn T1 chưa vào ĐK: {max_v_loaded} vs {max_v_base}"

    for f_key, bundle in res_loaded.frame_bundles.items():
        eq_rows = verify_global_equilibrium_all_combos(bundle)
        assert eq_rows and all(r.ok for r in eq_rows), f"Mất cân bằng tĩnh học (có tải T1) tại {f_key}"


def test_step3_workflow_gate_and_dirty_check():
    store = {"ng_workflow_state": create_default_workflow_state()}
    for nid in [
        "step1_project_info", "step1_col", "step1_beam", "step1_slab", "step1_wall",
        "step1_stair", "step1_substructure", "step1_overview_3d", "step2",
    ]:
        commit_node(nid, {"ok": True}, store=store, invalidate_downstream=False)

    assert is_step_unlocked("step3", store=store) is True
    assert is_step_unlocked("step4", store=store) is False

    payload_v1 = {"model_sig": "abc123", "include_wind": True, "use_wall_layout": True}
    assert evaluate_node_status("step3", payload_v1, store=store) == "unconfirmed"

    commit_node("step3", payload_v1, store=store, invalidate_downstream=True)
    assert evaluate_node_status("step3", payload_v1, store=store) == "confirmed"
    assert is_step_unlocked("step4", store=store) is True

    # Tắt gió hoặc đổi model_sig -> Step 3 tự chuyển dirty và khóa lại Step 4
    payload_v2 = {"model_sig": "abc123", "include_wind": False, "use_wall_layout": True}
    assert evaluate_node_status("step3", payload_v2, store=store) == "dirty"
