"""Unit tests cho Đợt 1:
1. Đồng nhất tên cao trình Dầm–Sàn Tầng 2..Tầng Mái trên bản vẽ CAD & bổ sung Mặt bằng Tầng 1 (Đà kiềng ±0.00).
2. Sửa lỗi đổi giải pháp móng không bị văng về tab Dầm (_normalize_tab_label_prefix).
3. Nhập & đồng bộ thông số Giằng móng / Đà kiềng cho Móng cọc ép xuyên suốt Tab 1 -> Truyền tải -> FEM -> Thiết kế thép -> BOQ -> BBS -> 3D.
"""

from core.analysis.building_analysis import analyze_full_building
from core.analysis.load_transfer import build_full_load_transfer_report
from core.boq import BOQSettings
from core.boq.boq_aggregator import aggregate_project_boq
from core.rebar_bbs_generator import generate_project_bbs_items
from models.project_model import ProjectInfo, get_effective_tie_beam_dims
from models.result_model import ProjectResults
from ui.pages.p4_rebar_design import design_neck_columns_and_tie_beams
from ui.ui_helpers import _normalize_tab_label_prefix
from utils.plotting import plot_ground_tie_beam_plan, plot_story_framing_plan, plot_story_plan


def test_story_framing_plan_title_matches_slab_level_and_ground_tie_beam_plan_renders():
    info = ProjectInfo()
    info.soil.tie_beam_b_mm = 250
    info.soil.tie_beam_h_mm = 450
    info.ensure_story_layouts(force_reset=True)

    fig0 = plot_story_framing_plan(info, story_index=0, dark_bg=True)
    title0 = str(fig0.layout.title.text or "")
    assert "Dầm–Sàn Tầng 2" in title0
    assert "Cột Tầng 1" in title0

    fig_roof = plot_story_framing_plan(info, story_index=len(info.stories) - 1, dark_bg=True)
    assert "Tầng Mái" in str(fig_roof.layout.title.text or "")

    fig_p0 = plot_story_plan(info, story_index=0)
    assert "Dầm–Sàn Tầng 2" in str(fig_p0.layout.title.text or "")

    fig_dk = plot_ground_tie_beam_plan(info, dark_bg=True)
    t_dk = str(fig_dk.layout.title.text or "")
    assert "Tầng 1" in t_dk and "250×450" in t_dk


def test_lazy_tab_prefix_keeps_foundation_tab_when_count_changes():
    assert _normalize_tab_label_prefix("⚓ Móng & Bản vẽ Móng (10)") == _normalize_tab_label_prefix("⚓ Móng & Bản vẽ Móng (2)")
    assert _normalize_tab_label_prefix("➖ Dầm (13)") == _normalize_tab_label_prefix("➖ Dầm (15)")


def test_pile_foundation_tie_beam_syncs_end_to_end():
    info = ProjectInfo()
    info.soil.foundation_type = "Móng cọc ép"
    info.soil.foundation_neck_height_m = 1.1
    info.soil.tie_beam_enabled = True
    info.soil.tie_beam_b_mm = 250
    info.soil.tie_beam_h_mm = 450
    info.soil.tie_beam_wall_load_kN_m = 6.5
    info.soil.tie_beam_rebar_count = 6
    info.soil.tie_beam_rebar_diam_mm = 18
    info.ensure_story_layouts(force_reset=True)

    assert get_effective_tie_beam_dims(info) == (250, 450)

    lt = build_full_load_transfer_report(info)
    assert lt.balance_ok is True
    assert lt.balance_err_des_kN <= 0.1

    full = analyze_full_building(info, include_wind=True, use_wall_layout=True)
    assert full.lt_vs_fem_diff_pct < 0.1
    assert full.all_tie_beam_envelopes
    assert all(b.b_mm == 250 and b.h_mm == 450 for b in full.all_tie_beam_envelopes)

    nk_res, dk_res = design_neck_columns_and_tie_beams(info, full, [], psi_val=0.8)
    assert len(dk_res) == len(full.all_tie_beam_envelopes)
    assert all(r["b_mm"] == 250 and r["h_mm"] == 450 for r in dk_res)
    assert all(r["top_left"]["rebar_label"] and r["bot_mid"]["rebar_label"] for r in dk_res)

    results = ProjectResults()
    results.neck_column_results = nk_res
    results.tie_beam_results = dk_res
    cfg = BOQSettings(
        tie_beam_b_mm=250,
        tie_beam_h_mm=450,
        tie_beam_rebar_count=6,
        tie_beam_rebar_diam_mm=18,
    )
    rep = aggregate_project_boq(info, results, cfg)
    assert any("250×450" in it.element_name for it in rep.concrete_items)
    assert any(("Giằng móng" in it.element_name or "Đà kiềng" in it.element_name) for it in rep.rebar_items)

    bbs = generate_project_bbs_items(info, results, tie_beam_b_mm=250, tie_beam_h_mm=450, tie_beam_d_mm=18)
    assert any("250×450" in m.element_name for m in bbs)
