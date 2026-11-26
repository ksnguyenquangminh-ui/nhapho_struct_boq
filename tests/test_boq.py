"""Unit test kiểm chứng toàn bộ module bóc tách khối lượng (BOQ - Giai đoạn 5)."""

from core.analysis.beam_analysis import FrameBuildConfig, analyze_townhouse_frame
from core.boq import BOQSettings
from core.boq.boq_aggregator import aggregate_project_boq
from core.design.beam_design import design_beam
from core.design.column_design import design_column
from core.design.foundation_design import design_pile_cap
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


def test_full_townhouse_boq_pipeline_realistic_norms():
    """Kiểm chứng chuỗi thiết kế -> BOQ cho nhà phố 4 tầng mặc định (4.5m x 16.5m = 297m2)."""
    info = ProjectInfo()
    results = ProjectResults()

    # Chạy khung & thiết kế mẫu Dầm, Cột, Móng cọc ép
    bundle = analyze_townhouse_frame(info, FrameBuildConfig())
    results.beam_results = [
        design_beam(
            b.member_id,
            b.story_name,
            b.span_m,
            b.b_mm,
            b.h_mm,
            b.M_left_neg_kNm,
            b.M_mid_pos_kNm,
            b.M_right_neg_kNm,
            b.V_max_kN,
            info.materials.concrete_grade,
            info.materials.main_rebar_grade,
            info.materials.stirrup_rebar_grade,
        ).to_dict()
        for b in bundle.beam_envelopes
    ]
    results.column_results = [
        design_column(
            c.member_id,
            c.story_name,
            c.height_m,
            c.b_mm,
            c.h_mm,
            [(c.N_max_kN, c.M_corr_Nmax_kNm), (c.N_corr_Mmax_kN, c.M_max_kNm)],
            info.materials.concrete_grade,
            info.materials.main_rebar_grade,
        ).to_dict()
        for c in bundle.column_envelopes
    ]
    results.foundation_results = [
        design_pile_cap(
            f"DC{i + 1}",
            f"Trục {i + 1}",
            550.0,
            660.0,
            30.0,
            200,
            300,
            250,
            400.0,
            1.5,
            info.materials.concrete_grade,
            info.materials.main_rebar_grade,
        ).to_dict()
        for i in range(10)
    ]

    report = aggregate_project_boq(info, results, BOQSettings())

    # Kiểm tra đồng bộ kết quả vào results.boq_summary
    assert results.boq_summary.total_concrete_m3 == report.kpi["total_concrete_gross_m3"]
    assert results.boq_summary.total_rebar_kg == report.kpi["total_rebar_gross_kg"]
    assert len(report.rebar_by_diameter_kg) >= 3

    # Kiểm tra định mức kinh tế - kỹ thuật nằm trong khoảng thực tế nhà phố 4 tầng
    assert 0.20 <= report.kpi["concrete_m3_per_m2"] <= 0.55
    assert 30.0 <= report.kpi["rebar_kg_per_m2"] <= 85.0
    assert 1.8 <= report.kpi["formwork_m2_per_m2"] <= 4.0
    assert report.kpi["total_pile_length_m"] > 0


def test_boq_fallback_without_prior_design():
    """Đảm bảo BOQ vẫn chạy an toàn không lỗi kể cả khi người dùng chưa chạy Bước 3-4."""
    info = ProjectInfo()
    results = ProjectResults()
    report = aggregate_project_boq(info, results)
    assert report.kpi["total_concrete_gross_m3"] > 0
    assert report.kpi["total_rebar_gross_kg"] > 0
    assert report.kpi["total_formwork_gross_m2"] > 0