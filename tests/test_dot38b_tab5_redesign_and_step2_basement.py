"""Kiểm thử hồi quy Đợt 38B — Tái thiết kế Tab 5 Phần ngầm (2 cột Sticky + Sub-tab + Đề xuất sơ bộ) & Tab Tải trọng Hầm Bước 2."""

from __future__ import annotations

from pathlib import Path

from core.loads.dead_live_load import get_default_finishing_layers
from core.workflow_state import (
    STEP2_SUBTAB_NODES,
    STEP2_SUBTABS,
    commit_p2_subtab,
    compute_payload_hash,
    is_p2_subtab_unlocked,
)
from models.project_model import ProjectInfo
from ui.components.p1_substructure_tab import suggest_substructure_by_stories
from ui.components.p2_basement_tab import plot_basement_lateral_pressure_diagram
from ui.components.p2_ground_loads import build_step2_payload
from ui.components.p2_pro_widgets import calc_basement_earth_water_summary

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_dot38b_tab5_removes_redundant_boundary_and_has_sticky_subtabs():
    """Tab 5 Phần ngầm bỏ 2 ô ranh đất dư thừa, bỏ input áp lực hầm, có sub-tab ngang & CSS sticky."""
    src = "\n".join((REPO_ROOT / _fp).read_text(encoding="utf-8") for _fp in ("ui/components/p1_substructure_tab.py", "ui/components/p1_substructure_helpers.py", "ui/components/p1_substructure_fnd_panel.py", "ui/components/p1_substructure_beams_panel.py"))
    assert "sub_fnd_show_bnd_" not in src
    assert "sub_fnd_bnd_off_" not in src
    assert "position: sticky" in src
    assert "sub_work_section_" in src
    assert "suggest_substructure_by_stories" in src

    geo_src = (REPO_ROOT / "ui/components/p1_geotech_foundation.py").read_text(encoding="utf-8")
    assert "sub_btn_suggest_stories_" in geo_src


def _make_project_with_stories(n_stories: int) -> ProjectInfo:
    import copy

    p = ProjectInfo()
    p.ensure_story_layouts()
    while len(p.stories) > n_stories:
        p.stories.pop()
    while len(p.stories) < n_stories:
        clone = copy.deepcopy(p.stories[-1])
        clone.name = f"Tầng {len(p.stories) + 1}"
        p.stories.append(clone)
    p.ensure_story_layouts()
    return p


def test_dot38b_suggest_substructure_by_stories_keeps_type_and_scales():
    """Nút Đề xuất sơ bộ theo số tầng giữ đúng loại móng và tự tăng kích thước móng/cọc/GM/ĐK hợp lý."""
    # 1. Móng cọc ép: 2 tầng vs 5 tầng
    p_low = _make_project_with_stories(2)
    p_low.soil.foundation_type = "Móng cọc ép"
    p_low.soil.pile_capacity_kN = 300.0
    res_low = suggest_substructure_by_stories(p_low)
    piles_low = max(int(it["n_piles"]) for it in p_low.soil.foundation_layout["items"])

    p_high = _make_project_with_stories(5)
    p_high.soil.foundation_type = "Móng cọc ép"
    p_high.soil.pile_capacity_kN = 300.0
    res_high = suggest_substructure_by_stories(p_high)
    piles_high = max(int(it["n_piles"]) for it in p_high.soil.foundation_layout["items"])

    assert p_high.soil.foundation_type == "Móng cọc ép"
    assert piles_high >= piles_low
    assert res_high["tie_sec_mm"][0] >= res_low["tie_sec_mm"][0]
    assert res_high["tie_sec_mm"][1] >= res_low["tie_sec_mm"][1]

    # 2. Móng đơn trên nền yếu nhà 5 tầng -> giữ nguyên loại móng nhưng phải phát cảnh báo gợi ý
    p_warn = _make_project_with_stories(5)
    p_warn.soil.foundation_type = "Móng đơn"
    p_warn.soil.soil_bearing_R0_kPa = 80.0
    res_warn = suggest_substructure_by_stories(p_warn)
    assert p_warn.soil.foundation_type == "Móng đơn"
    assert res_warn["warning_text"] != ""


def test_dot38b_step2_basement_subtab_workflow_and_dirty_check():
    """Bước 2 có sub-tab 'basement' nối tuần tự seismic -> basement -> transfer và băm payload nhạy thay đổi áp lực hầm."""
    assert [k for k, _ in STEP2_SUBTABS] == ["slab", "wall", "wind", "seismic", "basement", "transfer"]
    assert "step2_basement" in STEP2_SUBTAB_NODES

    store = {}
    assert not is_p2_subtab_unlocked("basement", store=store)
    for sid in ("slab", "wall", "wind", "seismic"):
        commit_p2_subtab(sid, {"ok": sid}, store=store)
    assert is_p2_subtab_unlocked("basement", store=store)
    assert not is_p2_subtab_unlocked("transfer", store=store)

    commit_p2_subtab("basement", {"ok": "basement"}, store=store)
    assert is_p2_subtab_unlocked("transfer", store=store)

    # Kiểm tra dirty-check hash thay đổi khi sửa tham số áp lực hầm
    info = ProjectInfo()
    info.basement.enabled = True
    info.basement.surcharge_q_kPa = 10.0
    info.ensure_story_layouts()
    layers = get_default_finishing_layers()

    h1 = compute_payload_hash(build_step2_payload(info, layers)["basement"])
    info.basement.surcharge_q_kPa = 18.0
    h2 = compute_payload_hash(build_step2_payload(info, layers)["basement"])
    assert h1 != h2


def test_dot38b_basement_summary_and_pressure_diagram():
    """calc_basement_earth_water_summary trả đủ key 'ok'/'uplift_ok' và biểu đồ áp lực vẽ đủ trace."""
    info = ProjectInfo()
    info.basement.enabled = True
    info.basement.mode = "ham_chim"
    info.basement.clear_height_m = 2.6
    info.basement.buried_depth_m = 2.6
    info.basement.water_table_depth_m = 1.0
    info.ensure_story_layouts()

    bm_sum = calc_basement_earth_water_summary(info, total_dead_std_kN=3000.0)
    assert bm_sum is not None
    assert "ok" in bm_sum and "uplift_ok" in bm_sum
    assert bm_sum["ok"] == bm_sum["uplift_ok"]
    assert bm_sum["pw_bot_kPa"] > 0.0

    fig = plot_basement_lateral_pressure_diagram(info, bm_sum)
    assert len(fig.data) >= 3
