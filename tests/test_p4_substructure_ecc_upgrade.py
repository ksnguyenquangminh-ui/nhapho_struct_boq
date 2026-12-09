"""tests/test_p4_substructure_ecc_upgrade.py
Kiểm thử hồi quy:
1. Kiểm toán lệch tâm ranh đất trên Giằng móng 200x350 không đạt -> tự động gợi ý tiết diện mới đạt chuẩn.
2. Nhấn Đồng ý cập nhật -> cập nhật đúng kích thước vào SubstructureBeamConfig & info.soil,
   chuyển hướng về đúng Bước 1 -> Tab Thông số đầu vào -> 5. Phần ngầm.
3. Các bước trước không thay đổi (Thông tin dự án, 1. Cột, 2. Dầm, 3. Sàn, 4. Cầu thang)
   GIỮ NGUYÊN trạng thái confirmed (Xanh, KHÔNG tạo nút khóa đỏ); chỉ hủy từ 5. Phần ngầm trở đi.
"""

from core.design.foundation_settlement_eccentric import (
    design_eccentric_footing_and_strap_beam,
    suggest_eccentric_strap_upgrades,
)
from core.design.preliminary_sizing import calc_preliminary_sizing
from core.loads.dead_live_load import get_default_finishing_layers
from core.workflow_state import (
    commit_node,
    evaluate_node_status,
    get_workflow_state,
    is_node_confirmed,
    is_p1_subtab_unlocked,
    is_p1_top_tab_unlocked,
    is_step_unlocked,
)
from models.project_model import ProjectInfo
from models.substructure_model import get_or_sync_substructure_config
from ui.components.foundation_advanced_view import apply_substructure_upgrade_and_redirect_to_step1
from ui.components.p1_layered_adapter import build_subtab_payload
from ui.pages.p1_project_setup import _build_p1_project_info_payload


def test_eccentric_strap_upgrade_suggestions_and_targeted_step1_substructure_redirect():
    info = ProjectInfo()
    info.soil.foundation_type = "Móng cọc ép"
    info.soil.pile_capacity_kN = 400.0
    info.soil.tie_beam_b_mm = 200
    info.soil.tie_beam_h_mm = 350
    info.ensure_story_layouts()
    layers = get_default_finishing_layers()
    k_ecc = 1.25

    # Mô phỏng móng biên giống hình ảnh báo lỗi (N_des lớn, e=0.25m, GM=200x350)
    f_rec = {
        "foundation_id": "DC-1-A",
        "axis_id": "1-A",
        "foundation_type": "Móng cọc ép",
        "L_m": 1.6,
        "B_m": 1.6,
        "Df_m": 1.2,
        "N_std_kN": 330.0,
        "N_design_kN": 392.5,
        "pile_count": 2,
        "pile_section_mm": 250,
        "P_allow_pile_kN": 400.0,
    }
    res_fail = design_eccentric_footing_and_strap_beam(
        info=info,
        found_rec=f_rec,
        eccentricity_m=0.25,
        strap_span_m=4.5,
        strap_b_mm=200,
        strap_h_mm=350,
    )
    assert res_fail["strap_ok"] is False
    assert len(res_fail["fail_reasons"]) >= 1

    # 1. Tự động dò phương án nâng cấp đạt chuẩn
    up_opts = suggest_eccentric_strap_upgrades(
        info=info,
        found_rec=f_rec,
        eccentricity_m=0.25,
        strap_span_m=4.5,
        cur_b_mm=200,
        cur_h_mm=350,
    )
    assert len(up_opts) >= 1
    best = up_opts[0]
    assert best["strap_ok"] is True
    assert best["b_mm"] >= 200 and best["h_mm"] > 350

    # 2. Giả lập người dùng đã xác nhận xuyên suốt từ Tab 1.1 -> Bước 4
    sess = {}
    commit_node("step1_project_info", _build_p1_project_info_payload(info), store=sess)
    rep = calc_preliminary_sizing(info, layers, k_ecc)
    all_det = rep.detailed_elements
    draft = {el.uid: (int(el.rec_b_mm), int(el.rec_h_mm)) for el in all_det}
    sess["prelim_draft_selections"] = dict(draft)

    for sid in ("col", "beam", "slab", "wall", "stair", "substructure", "overview_3d"):
        commit_node(f"step1_{sid}", build_subtab_payload(sid, info, draft, all_det, k_ecc), store=sess)
    for nid in ("step2_slab", "step2_wall", "step2_wind", "step2", "step3", "step4"):
        commit_node(nid, {"done": nid}, store=sess)

    assert is_step_unlocked("step4", store=sess) is True

    # 3. Người dùng nhấn Đồng ý nâng Giằng móng & quay về Tab 5. Phần ngầm
    out = apply_substructure_upgrade_and_redirect_to_step1(
        info=info,
        session_state=sess,
        ver=0,
        new_tie_dims=(best["b_mm"], best["h_mm"]),
        tie_scope="all_enabled",
        target_axis_id="1-A",
        reason_summary="Kiểm toán lệch tâm DC-1-A",
    )
    assert out["updated_ties"] > 0

    # Kiểm tra kích thước đã ghi vào info.soil và SubstructureBeamConfig
    assert info.soil.tie_beam_b_mm == best["b_mm"]
    assert info.soil.tie_beam_h_mm == best["h_mm"]
    cfg_after = get_or_sync_substructure_config(info)
    assert any(p.enabled and p.b_mm == best["b_mm"] and p.h_mm == best["h_mm"] for p in cfg_after.tie_pairs)

    # Kiểm tra điều hướng về đúng Bước 1 -> Thông số đầu vào -> 5. Phần ngầm
    wf = get_workflow_state(sess)
    assert wf["active_step"] == "step1"
    assert wf["active_p1_top_tab"] == "inputs"
    assert wf["active_p1_subtab"] == "substructure"
    assert sess.get("_p1_force_open_input_tab") is True
    assert sess.get("_p1_force_input_subtab") == "substructure"

    # 4. QUAN TRỌNG: Các tab TRƯỚC 5. Phần ngầm PHẢI GIỮ NGUYÊN XANH (không bị khóa đỏ!)
    assert evaluate_node_status("step1_project_info", _build_p1_project_info_payload(info), store=sess) == "confirmed"
    assert is_p1_top_tab_unlocked("inputs", store=sess) is True
    for prev_sid in ("col", "beam", "slab", "stair"):
        pl_prev = build_subtab_payload(prev_sid, info, draft, all_det, k_ecc)
        assert evaluate_node_status(f"step1_{prev_sid}", pl_prev, store=sess) == "confirmed", f"Tab {prev_sid} bi khoa do oan!"
        assert is_node_confirmed(f"step1_{prev_sid}", store=sess) is True

    # 5. Tab 5. Phần ngầm đang mở khóa để xác nhận lại; Tab 6 và Bước 2..4 bị khóa lại
    assert is_p1_subtab_unlocked("substructure", store=sess) is True
    assert is_node_confirmed("step1_substructure", store=sess) is False
    assert is_p1_subtab_unlocked("overview_3d", store=sess) is False
    assert is_step_unlocked("step2", store=sess) is False
    assert is_step_unlocked("step4", store=sess) is False
