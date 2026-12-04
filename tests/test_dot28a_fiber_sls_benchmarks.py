"""Kiểm thử Đợt 28A: Tích phân thớ 3D cột §8.1.2.7, Lò xo nền SSI, Giật cấp cột & 4 Verification Benchmarks."""

from core.analysis.load_transfer import build_full_load_transfer_report
from core.analysis.ssi_and_short_col import (
    compute_column_step_eccentricity_moments,
    compute_foundation_ssi_springs_6dof,
)
from core.analysis.verification_benchmarks import run_verification_manual_benchmarks
from core.design.column_fiber_biaxial import evaluate_column_biaxial_fiber_tcvn5574
from core.design.tcvn_anchorage_biaxial_checks import check_column_biaxial_tcvn5574
from models.project_model import GridSystem, ProjectInfo


def test_column_fiber_3d_interaction_and_biaxial_integration():
    res = evaluate_column_biaxial_fiber_tcvn5574(
        b_mm=250, h_mm=350, rebar_count=6, rebar_diam_mm=18,
        N_design_kN=550.0, Mx_design_kNm=55.0, My_design_kNm=30.0,
        concrete_grade="B25", main_rebar_grade="CB400-V",
    )
    assert res["ok"] is True
    assert 0.0 < res["dc_fiber"] < 1.0
    assert res["Mu_res_fiber_kNm"] > res["M_res_design_kNm"]
    assert "§8.1.2.7" in res["memo_md"]

    res_fail = evaluate_column_biaxial_fiber_tcvn5574(
        b_mm=200, h_mm=250, rebar_count=4, rebar_diam_mm=14,
        N_design_kN=700.0, Mx_design_kNm=95.0, My_design_kNm=65.0,
        concrete_grade="B20", main_rebar_grade="CB400-V",
    )
    assert res_fail["ok"] is False and res_fail["dc_fiber"] > 1.0

    col_rec = {
        "col_id": "C1-A-T1", "b_mm": 250, "h_mm": 350, "rebar_count": 6, "rebar_diam_mm": 18,
        "N_design_kN": 550.0, "Mx_max_kNm": 55.0, "My_max_kNm": 30.0, "M_design_kNm": 55.0,
    }
    bx = check_column_biaxial_tcvn5574(col_rec, "B25", "CB400-V")
    assert "dc_fiber" in bx and "fiber_memo_md" in bx and bx["fiber_ok"] is True


def test_ssi_springs_and_column_step_eccentricity_moments():
    info = ProjectInfo(grid=GridSystem(x_spans_m=[4.5], y_spans_m=[4.0, 4.0]))
    info.ensure_story_layouts()
    info.set_column_section_mm(info.stories[0], "1-A", 250, 400)
    info.set_column_section_mm(info.stories[1], "1-A", 200, 300)

    ssi = compute_foundation_ssi_springs_6dof(info)
    assert ssi["enabled"] is True
    assert len(ssi["springs_by_axis"]) == 6
    assert ssi["avg_Kz_kN_m"] > 10000.0
    assert "TCVN" in ssi["memo_md"]

    lt = build_full_load_transfer_report(info)
    lt_col_map = {(c.story_index, c.axis_id): c for c in lt.column_story_items}
    step_ms = compute_column_step_eccentricity_moments(info, lt_col_map)
    m_1a = next((x for x in step_ms if x["axis_id"] == "1-A" and x["level_idx"] == 1), None)
    assert m_1a is not None
    assert abs(m_1a["dex_mm"] - (-50.0)) < 1e-3
    assert abs(m_1a["dey_mm"] - (-25.0)) < 1e-3
    assert abs(m_1a["dMy_kNm"]) > 1.0


def test_verification_manual_4_benchmarks_all_pass():
    vb = run_verification_manual_benchmarks()
    assert vb["all_ok"] is True
    assert len(vb["rows"]) == 4
    assert all(r["ok"] for r in vb["rows"])
    assert "Verification Manual" in vb["memo_md"]
