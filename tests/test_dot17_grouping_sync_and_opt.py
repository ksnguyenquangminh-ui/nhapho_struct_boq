"""Kiểm thử Đợt 17: Gom nhóm 2 PA (PA1 vs PA2), Đồng bộ 1 nguồn khối lượng 3 Tab & 4 bài toán tối ưu kết cấu."""

from pathlib import Path

from core.boq import BOQSettings
from core.boq.grouping_and_sync import (
    build_synchronized_boq_bundle,
    compare_grouping_options,
)
from core.design.beam_design import design_beam
from core.design.column_design import design_column
from core.design.foundation_design import design_isolated_footing
from core.design.structural_optimization_suite import (
    analyze_two_way_value_engineering,
    check_and_design_combined_footing,
    check_beam_column_joint_dcm_actual,
    check_cantilever_long_term_deflection,
    design_boundary_strap_beam,
    design_slab_opening_trimmer_rebar,
)
from core.site_management import (
    generate_rough_quote_items,
    resolve_effective_site_profile,
    summarize_site_management,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


def _build_sample_design() -> tuple[ProjectInfo, ProjectResults]:
    info = ProjectInfo()
    info.ensure_story_layouts()
    res = ProjectResults()
    res.beam_results = [
        design_beam("DC-1-T1", "Tầng 1", 4.5, 200, 400, 65.0, 45.0, 65.0, 70.0, "B25", "CB400-V", "CB240-T").to_dict(),
        design_beam("DC-2-T1", "Tầng 1", 4.5, 200, 400, 58.0, 40.0, 58.0, 62.0, "B25", "CB400-V", "CB240-T").to_dict(),
        design_beam("DC-1-T2", "Tầng 2", 4.5, 200, 400, 48.0, 32.0, 48.0, 52.0, "B25", "CB400-V", "CB240-T").to_dict(),
        design_beam("DC-2-T2", "Tầng 2", 4.5, 200, 450, 20.0, 15.0, 20.0, 25.0, "B25", "CB400-V", "CB240-T").to_dict(),
    ]
    res.column_results = [
        design_column("C1-T1", "Tầng 1", 3.8, 220, 300, [(520.0, 25.0)], "B25", "CB400-V").to_dict(),
        design_column("C2-T1", "Tầng 1", 3.8, 220, 300, [(470.0, 22.0)], "B25", "CB400-V").to_dict(),
        design_column("C1-T2", "Tầng 2", 3.4, 250, 350, [(200.0, 10.0)], "B25", "CB400-V").to_dict(),
    ]
    f1 = design_isolated_footing(foundation_id='M1', axis_id='C1', N_std_kN=391.3, N_design_kN=450.0, M_design_kNm=20.0, col_b_mm=220, col_h_mm=300, R0_kPa=160.0, Df_m=1.5, concrete_grade='B25', rebar_grade='CB400-V').to_dict()
    f2 = design_isolated_footing(foundation_id='M2', axis_id='C2', N_std_kN=365.2, N_design_kN=420.0, M_design_kNm=18.0, col_b_mm=220, col_h_mm=300, R0_kPa=160.0, Df_m=1.5, concrete_grade='B25', rebar_grade='CB400-V').to_dict()
    res.foundation_results = [f1, f2]
    return info, res


def test_dot17_two_option_grouping_comparison_and_recommendation():
    """So sánh PA1 (gom theo tiết diện & nội lực) vs PA2 (gom & cắt 11.7m riêng từng tầng) và tự đề xuất PA tối ưu."""
    info, res = _build_sample_design()
    cmp = compare_grouping_options(info, res, boq_settings=BOQSettings())

    assert cmp["recommended_mode"] in ("pa1_similarity", "pa2_by_story")
    assert len(cmp["comparison_rows"]) == 3
    assert len(cmp["options"]["pa1_similarity"]["catalog"]) >= 3
    assert len(cmp["options"]["pa2_by_story"]["cutting"]["per_story_rows"]) >= 2

    # Kết quả gốc không bị đột biến khi chạy gom nhóm
    assert "typical_group_code" not in res.beam_results[0]


def test_dot17_single_source_of_truth_sync_across_3_tabs():
    """Khối lượng chốt cuối cùng đồng bộ 100% giữa Bước 5 (BOQ), Bước 6 (Xuất HS) & Quản Lý & Nghiệm Thu."""
    info, res = _build_sample_design()
    cfg = BOQSettings()

    bundle = build_synchronized_boq_bundle(info, res, cfg, grouping_mode="pa2_by_story", sync_bbs_rebar=True)
    boq_rep = bundle["boq_report"]
    sig = bundle["final_sync_signature"]

    # 1. Bước 5 -> Lưu vào results.boq_summary & sống sót qua JSON round-trip
    assert res.boq_summary.grouping_mode == "pa2_by_story"
    assert res.boq_summary.final_sync_signature == sig
    assert res.boq_summary.total_rebar_kg == boq_rep.kpi["total_rebar_gross_kg"]
    reloaded_res = ProjectResults.from_dict(res.to_dict())
    assert reloaded_res.boq_summary.grouping_mode == "pa2_by_story"
    assert reloaded_res.boq_summary.final_sync_signature == sig

    # 2. Quản Lý & Nghiệm Thu (chế độ linked) đọc chính xác khối lượng Bê tông & Cốt thép đã chốt
    info.site_management.mode = "linked"
    pf = resolve_effective_site_profile(info, boq_report=boq_rep)
    assert pf["boq_concrete_m3"] == boq_rep.kpi["total_concrete_gross_m3"]
    assert pf["boq_rebar_kg"] == boq_rep.kpi["total_rebar_gross_kg"]
    assert sum(pf["boq_rebar_by_diam"].values()) > 0.0

    # Báo giá Phần Thô tự lấy đúng khối lượng cốt thép đã chốt × hệ số nhân
    q_rough = generate_rough_quote_items(info, boq_rep, pf, default_multiplier=1.05)
    reb_q = next(q for q in q_rough if q.boq_link_key == "rebar")
    assert abs(reb_q.base_qty - round(boq_rep.kpi["total_rebar_gross_kg"], 1)) < 0.2
    assert reb_q.multiplier == 1.05

    summ = summarize_site_management(info, boq_report=boq_rep)
    assert summ["profile"]["boq_rebar_kg"] == boq_rep.kpi["total_rebar_gross_kg"]


def test_dot17_structural_optimization_suite_and_ui_wiring():
    """Kiểm chứng 4 bài toán tối ưu kết cấu nhà phố & gắn kết UI Bước 4, 5, 6, Quản Lý."""
    info, res = _build_sample_design()

    # 1. Value Engineering 2 chiều
    ve = analyze_two_way_value_engineering(info, res)
    assert len(ve["over_designed_rows"]) >= 1
    assert ve["estimated_savings_vnd"] > 0.0

    # 2. Móng giáp ranh: Dầm giằng cân bằng & Móng hợp khối
    strap = design_boundary_strap_beam(350.0, 480.0, 4.5, 1.4, 300, 300, 600)
    assert strap["overall_status"] == "ĐẠT"
    assert strap["M_strap_neg_kNm"] > 0.0
    comb = check_and_design_combined_footing(320.0, 450.0, 3.2, 160.0)
    assert comb["overall_status"] == "ĐẠT"
    assert comb["L_comb_m"] > 3.2

    # 3. Lõi nút khung & Cột khỏe - Dầm yếu DCM từ thép thực tế
    dcm = check_beam_column_joint_dcm_actual(info, res)
    assert dcm["checked"] is True
    assert len(dcm["rows"]) >= 2

    # 4. Võng dài hạn Ban công công-xôn & Thép gia cường lỗ mở sàn
    bc = check_cantilever_long_term_deflection(1.5, 120, 7.5, 5.5)
    assert bc["f_total_mm"] > 0.0 and bc["f_allow_mm"] == 10.0
    trim = design_slab_opening_trimmer_rebar(2.0, 2.5)
    assert "Ø" in trim["trimmer_edge_X_bot"] and "2Ø12" in trim["corner_diag_45"]

    # 5. Xác nhận gắn kết UI đầy đủ 4 trang
    root = Path(__file__).resolve().parent.parent
    assert "render_step4_optimization_and_special_checks" in (root / "ui/pages/p4_rebar_design.py").read_text(encoding="utf-8")
    assert "render_grouping_compare_panel" in (root / "ui/pages/p5_boq.py").read_text(encoding="utf-8")
    assert "build_synchronized_boq_bundle" in (root / "ui/pages/p6_export.py").read_text(encoding="utf-8")
    assert "build_synchronized_boq_bundle" in (root / "ui/pages/p7_site_management.py").read_text(encoding="utf-8")
