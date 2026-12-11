"""Kiểm thử hồi quy Đợt 102A:
1. Đồng bộ dầm console 200×350 sang Tầng 3, 4 (kể cả khi `draft` và `balcony_configs` tầng đích còn lưu 150×250) không bị nhảy ngược về 150×250.
2. Sơ đồ FEM phân biệt rõ ● Nút FEM hội tụ vs ○ Khớp M=0 (Pin-Pin màu cam) + bảng chú giải; bỏ hộp đỏ 100 trên dầm console/môi vẽ tay.
3. Mô-đun `full_model_auditor.py` kiểm toán toàn nhà 7 nhóm & bắt chính xác lỗi biến hình cơ cấu khi dầm môi Pin-Pin thiếu 1 dầm console đỡ.
"""

from __future__ import annotations

from pathlib import Path

from core.design.preliminary_sizing import calc_preliminary_sizing
from core.geometry.beam_cad_sync import build_story_beam_cad_payload
from core.geometry.cad_story_scope import EDIT_SCOPE_ALL, propagate_beam_commit_by_scope
from core.geometry.full_model_auditor import audit_full_structural_model
from models.project_model import ProjectInfo, StoryBeam

ROOT = Path(__file__).resolve().parent.parent


def test_dot102a_propagate_console_200x350_overrides_stale_draft_150x250() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()
    W, L = round(float(info.grid.total_width_m), 3), round(float(info.grid.total_length_m), 3)

    info.stories[1].beams.append(
        StoryBeam("DP-1-OLD", "DP1", "Dầm console", 0.1, L, 0.1, round(L + 1.2, 3), 150, 250, True, True, "Dầm giữa", end_release="cantilever")
    )
    info.stories[1].balcony_configs["BC-REAR"] = {"console_b_mm": 150, "console_h_mm": 250, "edge_b_mm": 150, "edge_h_mm": 250}

    rep_old = calc_preliminary_sizing(info)
    draft = {el.uid: (150, 250) for el in rep_old.detailed_elements if el.category == "Dầm"}

    info.stories[0].beams.append(
        StoryBeam("DP-0-1", "DP1", "Dầm console", 0.1, L, 0.1, round(L + 1.2, 3), 200, 350, True, True, "Dầm giữa", end_release="cantilever")
    )
    synced = propagate_beam_commit_by_scope(info, 0, EDIT_SCOPE_ALL, lock_state=True, draft=draft)
    assert 1 in synced

    rep_new = calc_preliminary_sizing(info)
    st1_beam_els = [el for el in rep_new.detailed_elements if el.category == "Dầm" and el.story_tag == "T2"]
    pl_st1 = build_story_beam_cad_payload(info, 1, "Sàn Tầng 3", st1_beam_els, draft, locked=True)
    dp1_st1 = next(b for b in pl_st1["beams"] if b["label"] == "DP1")
    assert (dp1_st1["b_mm"], dp1_st1["h_mm"]) == (200, 350)


def test_dot102a_full_model_audit_and_frontend_distinct_hinge_visual() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()
    W, L = round(float(info.grid.total_width_m), 3), round(float(info.grid.total_length_m), 3)
    # 1. Kịch bản đủ 2 dầm console đỡ 2 đầu dầm môi Pin-Pin -> sạch lỗi
    info.stories[0].beams.extend(
        [
            StoryBeam("DP-0-1", "DP1", "Dầm console", 0.1, L, 0.1, round(L + 1.2, 3), 200, 350, True, True, "Dầm giữa", end_release="cantilever"),
            StoryBeam("DP-0-2", "DP2", "Dầm console", round(W - 0.1, 3), L, round(W - 0.1, 3), round(L + 1.2, 3), 200, 350, True, True, "Dầm giữa", end_release="cantilever"),
            StoryBeam("DM-0-3", "DM3", "Dầm môi", 0.0, round(L + 1.1, 3), W, round(L + 1.1, 3), 200, 350, True, True, "Dầm giữa", end_release="pin_pin"),
        ]
    )
    aud = audit_full_structural_model(info)
    assert aud["ready_for_step2"] is True
    assert aud["error_count"] == 0
    assert aud["stair"]["ok"] is True
    assert "neo=" in aud["stair"]["note"] and not aud["stair"]["note"].endswith("neo=")
    assert aud["load_transfer"]["total_t1_des_kN"] > 0.0
    assert aud["fem_mode_advice"] == "3D_RECOMMENDED"
    assert aud["fem3d_direct_secondary_count"] >= 3 and len(aud["fem3d_modeling_gaps"]) == 0

    # 2. Kịch bản thiếu dầm console thứ 2 -> dầm môi Pin-Pin có 1 đầu tự do => phải chặn lỗi CHK-REL-INSTAB
    info.stories[0].beams = [b for b in info.stories[0].beams if b.beam_id != "DP-0-2"]
    aud_bad = audit_full_structural_model(info)
    assert aud_bad["ready_for_step2"] is False
    assert any("CHK-REL-INSTAB" in e for e in aud_bad["errors"])

    osnap_js = (ROOT / "ui/components/struct_cad_editor/frontend/cad_osnap_tools.js").read_text(encoding="utf-8")
    beam_js = (ROOT / "ui/components/struct_cad_editor/frontend/layer_beams.js").read_text(encoding="utf-8")
    assert "fem-analytical-legend" in osnap_js
    assert 'stroke="#fb923c"' in osnap_js
    assert 'bm.beam_type === "Dầm console" || bm.beam_type === "Dầm môi"' in beam_js
