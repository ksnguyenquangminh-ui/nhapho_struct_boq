"""Kiểm thử hồi quy Đợt 7 — Đồng bộ 6 bước (2D/3D/Bán hầm/Hầm chìm/Thang máy/Cầu thang) & chuẩn công thức TCVN."""

from __future__ import annotations

import pytest

from core.analysis.building_analysis import analyze_full_building
from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.analysis.verification import verify_global_equilibrium_all_combos
from core.auto_test_runner import run_auto_test_6_steps
from core.design.advanced_tcvn_checks import check_column_biaxial_tcvn5574
from core.design.basement_design import design_basement_system
from core.design.beam_design import design_beam
from core.design.column_design import _solve_symmetrical_as_one_face, design_column_biaxial
from core.design.slab_design import _estimate_deflection_mm
from core.loads.dead_live_load import get_default_finishing_layers
from core.qa_qc_gatekeeper import evaluate_project_qa_qc
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


@pytest.mark.parametrize(
    "bm_mode,elev_on",
    [
        ("ban_ham", False),
        ("ham_chim", False),
        ("ban_ham", True),
    ],
)
def test_dot7_2d_and_3d_equilibrium_and_qc02_pass_with_basement_and_elevator(bm_mode, elev_on):
    """Phản lực lò xo vách hầm được cộng vào cân bằng 2D và QC-02 PASS ở cả chế độ 2D lẫn 3D."""
    layers = get_default_finishing_layers()
    info = ProjectInfo()
    info.basement.enabled = True
    info.basement.mode = bm_mode
    if elev_on:
        info.elevator.enabled = True
        info.elevator.shaft_type = "vach_btct"

    res2d = analyze_full_building(info, layers, include_wind=True, use_wall_layout=True)
    res3d = analyze_full_building_3d(info, layers, include_wind=True, use_wall_layout=True, rigid_diaphragm=True, res2d_ref=res2d)

    # 2D equilibrium must pass across every frame bundle & combo including springs
    for fk, fb in res2d.frame_bundles.items():
        eq_rows = verify_global_equilibrium_all_combos(fb, include_sls=True)
        assert eq_rows, f"Empty eq_rows for {fk}"
        for row in eq_rows:
            assert row.ok, f"2D eq fail [{fk} / {row.combo_code}]: dFx={row.err_Fx_kN}, dFy={row.err_Fy_kN}, dM={row.err_MO_kNm}"

    # QC-02 must PASS for both 2D and 3D results
    qa2 = evaluate_project_qa_qc(info, ProjectResults(), full_res=res2d, stale_parts=[], finishing_layers=layers)
    qa3 = evaluate_project_qa_qc(info, ProjectResults(), full_res=res3d, stale_parts=[], finishing_layers=layers)
    qc02_2d = next(c for c in qa2["checks"] if c["code"] == "QC-02")
    qc02_3d = next(c for c in qa3["checks"] if c["code"] == "QC-02")
    assert qc02_2d["status"] == "PASS", qc02_2d
    assert qc02_3d["status"] == "PASS", qc02_3d
    assert "3D" in qc02_3d["criterion"]


def test_dot7_3d_beam_torsion_populated_in_envelope():
    """BeamEnvelope từ khung 3D phải lưu T_max_kNm (không bị rơi mất khi chuyển sang Bước 4)."""
    layers = get_default_finishing_layers()
    info = ProjectInfo()
    info.basement.enabled = True
    info.basement.mode = "ban_ham"
    info.elevator.enabled = True
    info.elevator.shaft_type = "vach_btct"

    res2d = analyze_full_building(info, layers, include_wind=True, use_wall_layout=True)
    res3d = analyze_full_building_3d(info, layers, include_wind=True, use_wall_layout=True, rigid_diaphragm=True, res2d_ref=res2d)
    t_vals = [float(getattr(b, "T_max_kNm", 0.0) or 0.0) for b in res3d.all_beam_envelopes]
    assert max(t_vals, default=0.0) > 0.1
    assert abs(max(t_vals) - float(res3d.space_frame_summary.get("max_beam_torsion_kNm", 0.0))) < 1e-2


def test_dot7_beam_support_stirrup_max_150mm_for_h_le_450():
    """TCVN 5574:2018 §10.3.13: Dầm cao h <= 450mm phải có bước đai gối <= min(h/2, 150mm)."""
    res = design_beam(
        beam_id="D-400",
        story_name="Tầng 2",
        span_m=4.5,
        b_mm=200,
        h_mm=400,
        M_left_neg_kNm=45.0,
        M_mid_pos_kNm=35.0,
        M_right_neg_kNm=45.0,
        V_max_kN=35.0,
        concrete_grade="B25",
        main_rebar_grade="CB400-V",
        stirrup_rebar_grade="CB240-T",
    )
    assert res.shear.ok is True
    assert res.shear.s_support_mm <= 150


def test_dot7_column_tension_branch_and_biaxial_eta_sync():
    """Cột chịu lực kéo dọc N < 0 (ULS-6/7) phải tính theo kéo lệch tâm; eta 2D/Bresler dùng chung phi_l=1.5 và Is thực."""
    as_f, _lam, eta, case_name, ok = _solve_symmetrical_as_one_face(
        N_kN=-60.0,
        M_kNm=35.0,
        b_mm=200,
        h_mm=300,
        h0_mm=257.0,
        a_mm=43.0,
        l0_mm=2720.0,
        Rb_MPa=14.5,
        Eb_MPa=30000.0,
        Rs_MPa=350.0,
        Rsc_MPa=350.0,
        Es_MPa=200000.0,
        xi_R=0.5333,
    )
    assert ok is True
    assert eta == 1.0
    assert "Kéo lệch tâm" in case_name
    assert as_f > 400.0

    col_t = design_column_biaxial(
        "C1-T1", "Tầng 1", 3.4, 200, 300,
        triplets_N_Mx_My=[(-60.0, 35.0, 12.0), (450.0, 20.0, 10.0)],
        concrete_grade="B25",
        main_rebar_grade="CB400-V",
    )
    assert col_t.As_total_calc_mm2 >= 2.0 * as_f - 5.0

    bx = check_column_biaxial_tcvn5574(
        {
            "col_id": "C-CHECK",
            "story_name": "Tầng 1",
            "b_mm": 200,
            "h_mm": 300,
            "height_m": 3.8,
            "rebar_count": 6,
            "rebar_diam_mm": 18,
            "N_design_kN": 480.0,
            "Mx_max_kNm": 45.0,
            "My_max_kNm": 18.0,
            "psi_length_factor": 0.8,
        },
        "B25",
        "CB400-V",
    )
    assert bx["eta_x"] >= 1.0
    assert bx["eta_y"] >= 1.0


def test_dot7_slab_cantilever_deflection_limit_L_over_100():
    """Phụ lục G TCVN 2737:2023: công-xôn ban công dùng nhịp quy đổi 2*L -> [f] = 2*L/200 = L/100."""
    _f, allow_mm, _ok = _estimate_deflection_mm(
        l1_m=1.2,
        thickness_mm=120,
        q_std_kN_m2=6.5,
        Eb_MPa=30000.0,
        edge_condition="cong_xon",
        slab_type="Sàn 1 phương",
        cantilever_edge_line_load_std_kN_m=2.0,
    )
    assert allow_mm == pytest.approx(12.0, abs=0.05)


def test_dot7_basement_garage_live_gamma_130():
    """Hoạt tải gara bản đáy & ram dốc tầng hầm dùng gamma_f = 1.30 theo TCVN 2737:2023."""
    info = ProjectInfo()
    info.basement.enabled = True
    info.basement.mode = "ban_ham"
    bm = design_basement_system(info)
    # q_ramp_des = 1.10*25*0.18 + 1.20*1.5 + 1.30*4.0 = 11.95 kPa; L=2.8m -> M = 11.95*2.8^2/10 = 9.37 kNm/m
    assert bm.ramp_M_des_kNm_m == pytest.approx(9.37, abs=0.02)
    assert bm.overall_status in ("ĐẠT", "KHÔNG ĐẠT")


def test_dot7_auto_test_runner_syncs_p3_keys_and_qa_counts():
    """Chế độ Test tự động phải ghi đúng khóa cache Bước 3 và đọc đúng pass_count/warn_count/fail_count."""
    state = {}
    summary = run_auto_test_6_steps(state, scenario_key="basement_elev_3d")
    assert "_p3_solved_2d_sig" in state and "_p3_solved_3d_sig" in state
    assert "_p3_solved_2d_opts" in state and "_p3_solved_3d_opts" in state
    assert summary["qa_pass"] > 0
    assert summary["qa_status"] in ("PASS", "WARN", "FAIL")
    # Với kịch bản Bán hầm + Thang máy 3D, QC-02 phải không còn báo FAIL giả
    qa = evaluate_project_qa_qc(
        state["project_info"],
        state["results"],
        full_res=state["building_analysis"],
        stale_parts=[],
        finishing_layers=state["slab_layers"],
    )
    qc02 = next(c for c in qa["checks"] if c["code"] == "QC-02")
    assert qc02["status"] == "PASS", qc02
