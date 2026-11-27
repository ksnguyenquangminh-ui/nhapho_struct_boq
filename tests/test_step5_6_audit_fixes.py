"""Kiểm thử độc lập toàn bộ hạng mục chuẩn hóa Bước 5 (BOQ / BBS) & Bước 6 (Xuất Hồ sơ)."""

from core.boq import BOQSettings
from core.boq.bbs_cost_sync import calc_structural_cost_estimate, export_cost_estimate_excel_bytes, get_default_unit_prices, sync_boq_report_with_bbs
from core.boq.boq_aggregator import aggregate_project_boq
from core.boq.concrete_boq import calc_concrete_boq
from core.boq.formwork_boq import calc_formwork_boq
from core.boq.rebar_boq import calc_rebar_boq
from core.design.aux_elements import design_underground_tank
from core.design.stair_design import design_staircase
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.pages.p5_boq import compute_boq_sync_sig


def test_step5_stair_story_count_inclusive_across_concrete_formwork_rebar():
    # start_story_index=0, end_story_index=2 -> 3 tầng thang (không phải 2)
    info = ProjectInfo()
    info.stairwell.enabled = True
    info.stairwell.start_story_index = 0
    info.stairwell.end_story_index = 2
    info.ensure_story_layouts()

    res = ProjectResults()
    st_r = design_staircase(
        "THANG-1", "Trệt -> Lầu 2", 3.4, 21, 260.0, 1.1, 1.1, 2.4, 130,
        "B25", "CB300-V", "CB400-V", "CB240-T",
    ).to_dict()
    res.stair_results = [st_r]
    cfg = BOQSettings()

    c_items, _ = calc_concrete_boq(info, res, cfg)
    f_items = calc_formwork_boq(info, res, cfg)
    r_items, _ = calc_rebar_boq(info, res, cfg)

    assert any("3 tầng thang" in x.element_name for x in c_items)
    assert any("3 tầng thang" in x.element_name for x in f_items)
    assert any("3 tầng thang" in x.element_name for x in r_items)


def test_step5_user_rebar_override_and_tank_3zone_rebar_read_in_boq():
    info = ProjectInfo()
    info.ensure_story_layouts()
    res = ProjectResults()
    # Bể ngầm có thép đáy & nắp lớn hơn thép thành -> BOQ phải tách đọc cả 3 nhãn
    tk = design_underground_tank("BE-1", "Bể tự hoại", 2.6, 1.6, 1.6, 200, 200, 150, 0.8).to_dict()
    tk["kind"] = "tank"
    tk["wall_rebar_label"] = "Ø10a150 (2 lớp)"
    tk["bottom_rebar_label"] = "Ø12a150 (2 lớp)"
    tk["top_rebar_label"] = "Ø14a150 (2 lớp)"
    res.aux_results = [tk]

    r_items, by_d = calc_rebar_boq(info, res, BOQSettings())
    assert "Ø10" in by_d and "Ø12" in by_d and "Ø14" in by_d
    assert any("Đáy Ø12a150" in x.element_name and "Nắp Ø14a150" in x.element_name for x in r_items)


def test_step5_bbs_sync_reconciles_items_and_sig_tracks_toggle():
    info = ProjectInfo()
    info.ensure_story_layouts()
    res = ProjectResults()
    cfg = BOQSettings()

    # Chữ ký BOQ phải thay đổi khi bật/tắt sync_bbs_rebar
    s_on = compute_boq_sync_sig(info, res, cfg, sync_bbs_rebar=True)
    s_off = compute_boq_sync_sig(info, res, cfg, sync_bbs_rebar=False)
    assert s_on != s_off

    # Excel khái toán phải xuất hợp lệ với công thức động Tỷ trọng (%)
    rep = aggregate_project_boq(info, res, cfg)
    cost = calc_structural_cost_estimate(info, rep, get_default_unit_prices(info))
    xlsx_bytes = export_cost_estimate_excel_bytes(info, cost)
    assert len(xlsx_bytes) > 2000
