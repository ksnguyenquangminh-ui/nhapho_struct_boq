"""Unit test kiểm chứng module tính cột nén lệch tâm và phân tích khung nhà phố."""

from core.analysis.beam_analysis import FrameBuildConfig, analyze_townhouse_frame
from core.design.column_design import design_column
from models.project_model import ProjectInfo


def test_column_design_passes_typical_load():
    res = design_column(
        col_id="C1-T1",
        story_name="Tầng Trệt",
        height_m=3.8,
        b_mm=200,
        h_mm=300,
        pairs_N_M=[(650.0, 35.0), (420.0, 60.0)],
        concrete_grade="B25",
        main_rebar_grade="CB400-V",
    )
    assert res.overall_status == "ĐẠT"
    assert res.As_total_prov_mm2 >= res.As_total_req_mm2
    assert res.rebar_count in (4, 6, 8)


def test_full_townhouse_frame_analysis():
    info = ProjectInfo()
    bundle = analyze_townhouse_frame(info, FrameBuildConfig())
    assert len(bundle.combo_solutions) >= 9
    assert len(bundle.beam_envelopes) == info.num_stories * len(info.grid.x_spans_m)
    assert all(r.N_max_kN > 0 for r in bundle.support_envelopes)