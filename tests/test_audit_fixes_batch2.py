"""Kiểm thử Đợt 2: Khớp khối lượng thép BOQ <-> BBS (gồm Móng & Cổ cột dự phòng) và bảo toàn tổng theo tầng."""

from core.analysis.building_analysis import analyze_full_building
from core.boq.bbs_cost_sync import sync_boq_report_with_bbs
from core.boq.boq_aggregator import aggregate_project_boq
from core.design.beam_design import design_beam
from core.design.column_design import design_column
from core.design.slab_design import design_slab_panel
from core.loads.dead_live_load import get_default_finishing_layers
from core.rebar_bbs_generator import generate_project_bbs_items
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.pages.p1_project_setup import _resize_stories_count
from ui.pages.p4_rebar_design import _autogenerate_slabs_with_keys


def test_bbs_includes_foundation_and_neck_fallback_and_matches_boq_closely():
    info = ProjectInfo(project_name="Test BOQ BBS Sync Batch 2")
    _resize_stories_count(info, 5)
    info.ensure_story_layouts(force_reset=False)
    layers = get_default_finishing_layers()
    full_res = analyze_full_building(info, finishing_layers=layers)

    results = ProjectResults()
    slabs, _ = _autogenerate_slabs_with_keys(info)
    for sp in slabs:
        results.slab_results.append(
            design_slab_panel(sp, info.materials.concrete_grade, info.materials.slab_rebar_grade, layers).to_dict()
        )
    for b_env in full_res.all_beam_envelopes:
        br = design_beam(
            b_env.member_id, b_env.story_name, b_env.span_m, b_env.b_mm, b_env.h_mm,
            b_env.M_left_neg_kNm, b_env.M_mid_pos_kNm, b_env.M_right_neg_kNm, b_env.V_max_kN,
            info.materials.concrete_grade, info.materials.main_rebar_grade, info.materials.stirrup_rebar_grade,
            M_left_pos_kNm=b_env.M_left_pos_kNm, M_right_pos_kNm=b_env.M_right_pos_kNm,
        ).to_dict()
        br["beam_type"] = b_env.beam_type
        results.beam_results.append(br)
    for c_env in full_res.all_column_envelopes:
        pairs = [
            (float(c_env.N_max_kN), float(getattr(c_env, "M_corr_Nmax_kNm", c_env.M_max_kNm))),
            (float(getattr(c_env, "N_corr_Mmax_kN", c_env.N_max_kN)), float(c_env.M_max_kNm)),
        ]
        cr = design_column(
            c_env.member_id, c_env.story_name, float(getattr(c_env, "height_m", 3.4)),
            c_env.b_mm, c_env.h_mm, pairs, info.materials.concrete_grade, info.materials.main_rebar_grade,
        ).to_dict()
        cr["axis_label"] = c_env.axis_label
        results.column_results.append(cr)

    # 1. Trước khi đồng bộ: BBS phải đã có nhóm "Móng" (gồm lưới móng + cổ cột) và lệch < 5% so với BOQ Net
    boq = aggregate_project_boq(info, results)
    bbs = generate_project_bbs_items(info, results)
    fnd_bbs_kg = sum(it.total_weight_kg for it in bbs if it.component_group == "Móng")
    assert fnd_bbs_kg > 900.0

    bbs_tot = sum(it.total_weight_kg for it in bbs)
    boq_net = boq.kpi["total_rebar_net_kg"]
    diff_pct = abs(bbs_tot - boq_net) / max(1.0, boq_net) * 100.0
    assert diff_pct < 5.0, f"BBS ({bbs_tot:.1f} kg) còn lệch {diff_pct:.2f}% so với BOQ Net ({boq_net:.1f} kg)"

    # 2. Sau khi sync_boq_report_with_bbs: tổng theo tầng == tổng rebar_items == KPI (sai số <= 0.2 kg)
    sync_res = sync_boq_report_with_bbs(info, results, boq)
    assert sync_res["synced"] is True
    sum_items = round(sum(it.gross_qty for it in boq.rebar_items), 1)
    sum_story = round(sum(r["Cốt thép (kg)"] for r in boq.story_summary_table), 1)
    kpi_gross = round(boq.kpi["total_rebar_gross_kg"], 1)
    assert abs(sum_items - kpi_gross) <= 0.2
    assert abs(sum_story - kpi_gross) <= 0.2
