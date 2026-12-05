"""Kiểm thử hồi quy Đợt 38B — Nút Áp dụng toàn bộ cấu kiện chỉ lấy đúng cấu kiện trong Bảng sơ bộ toàn nhà & đồng bộ sang Bước 2."""

from __future__ import annotations

from pathlib import Path

import pytest

from core.analysis.load_transfer import build_full_load_transfer_report
from core.design.preliminary_sizing import calc_preliminary_sizing
from models.project_model import ProjectInfo, make_foundation_id
from ui.components.p1_overview_helpers import (
    apply_overview_drawn_elements_to_project,
    evaluate_overview_apply_readiness,
)
from ui.components.p1_substructure_tab import suggest_substructure_by_stories

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_dot38b_blocks_apply_when_no_elements_drawn():
    """Khi chưa vẽ Cột, Dầm, Sàn: không cho phép áp dụng 118 cấu kiện mặc định sang Bước 2."""
    info = ProjectInfo()
    info.stairwell.enabled = False
    info.ensure_story_layouts()
    rep = calc_preliminary_sizing(info)
    draft = {el.uid: (int(el.rec_b_mm), int(el.rec_h_mm)) for el in rep.detailed_elements}

    ready = evaluate_overview_apply_readiness(info, rep.detailed_elements, draft)
    assert ready["can_apply"] is False
    assert ready["drawn_els"] == []
    assert ready["total_overview_count"] == 0
    assert len(ready["blocking_reasons"]) == 3

    with pytest.raises(ValueError, match="Chưa đủ cấu kiện bắt buộc"):
        apply_overview_drawn_elements_to_project(info, draft, rep)


def test_dot38b_apply_only_drawn_stories_and_syncs_step2_load_transfer():
    """Chỉ vẽ 2/4 tầng -> Áp dụng chỉ lấy đúng cấu kiện 2 tầng đã vẽ và Bước 2 không nhận tải của 2 tầng chưa vẽ."""
    info = ProjectInfo()
    info.stairwell.enabled = False
    info.soil.foundation_type = "Móng đơn"
    info.ensure_story_layouts()

    for si in (0, 1):
        info.set_column_draw_confirmed(si, True)
        info.beam_draw_confirmed[str(si)] = True
        info.slab_draw_confirmed[str(si)] = True

    suggest_substructure_by_stories(info)
    it0 = info.soil.foundation_layout["items"][0]
    it0["b_m"] = 2.10
    it0["l_m"] = 2.30
    it0["h_m"] = 0.60

    rep = calc_preliminary_sizing(info)
    draft = {el.uid: (int(el.rec_b_mm), int(el.rec_h_mm)) for el in rep.detailed_elements}

    ready = evaluate_overview_apply_readiness(info, rep.detailed_elements, draft)
    assert ready["can_apply"] is True
    for el in ready["drawn_els"]:
        if el.category in ("Cột", "Dầm", "Sàn & Ban công"):
            assert el.story_index in (0, 1), f"Cấu kiện chưa vẽ lọt vào tập áp dụng: {el.uid}"

    res = apply_overview_drawn_elements_to_project(info, draft, rep)
    assert len(res["applied_snapshot"]) == len(ready["drawn_els"])
    assert len(res["applied_snapshot"]) < len(rep.detailed_elements)

    for si in (2, 3):
        st_un = info.stories[si]
        assert all(not bm.active for bm in st_un.beams)
        assert all(m == "Trống" for m in st_un.bay_modes.values())
        assert info.get_active_column_axes(story_index=si) == []

    f_id0 = make_foundation_id(info.soil.foundation_type, it0["axis"])
    assert info.foundation_prelim_dims.get(f_id0) == [2100, 2300]

    lt = build_full_load_transfer_report(info)
    slab_stories_in_lt = {s.story_index for s in lt.slab_items}
    assert slab_stories_in_lt.issubset({0, 1})
    assert 2 not in slab_stories_in_lt and 3 not in slab_stories_in_lt


def test_dot38b_workspace_apply_section_bound_to_overview_readiness():
    """Khối nút Áp dụng ở Tab 6 trong p1_input_workspace.py phải dùng evaluate_overview_apply_readiness & khóa khi thiếu cấu kiện."""
    src = (REPO_ROOT / "ui/components/p1_input_workspace.py").read_text(encoding="utf-8")
    apply_part = src.split("# --- CHỈ Ở TAB 6 (SƠ BỘ TOÀN NHÀ):")[1].split('exp1, exp2 = st.columns(2, gap="small")')[0]
    assert "evaluate_overview_apply_readiness(" in apply_part
    assert "apply_overview_drawn_elements_to_project(" in apply_part
    assert "disabled=not ov_can_apply" in apply_part
    assert "len(all_detailed)" not in apply_part
