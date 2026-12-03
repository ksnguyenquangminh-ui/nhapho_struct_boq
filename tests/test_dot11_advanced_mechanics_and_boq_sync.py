"""Bộ kiểm chuẩn Đợt 11: Đồng bộ BOQ/BBS (Thang máy & Cột cấy) + 3 tính năng nâng cao có công tắc Bật/Tắt & thuyết minh TCVN."""

import inspect

from core.analysis.advanced_fem_mechanics import (
    calc_cqc_correlation_matrix,
    evaluate_global_stability,
    local_stiffness_2d_timoshenko,
    local_stiffness_3d_timoshenko,
)
from core.analysis.building_analysis import analyze_full_building
from core.analysis.frame_solver import FrameMember, FrameNode, solve_frame_2d
from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.analysis.space_frame_solver_3d import FrameMember3D, FrameNode3D, solve_space_frame_3d
from core.auto_test_runner import run_auto_test_6_steps
from core.boq import BOQSettings
from core.boq.boq_aggregator import aggregate_project_boq
from core.design.elevator_design import design_elevator_system
from core.design.transfer_beam_design import design_all_transfer_systems
from core.loads.dead_live_load import get_default_finishing_layers
from core.rebar_bbs_generator import generate_project_bbs_items
from exporters.pdf_report_exporter import export_report_to_pdf_bytes
from exporters.word_report_exporter import export_report_to_word_bytes
from models.project_model import PlantedColumnConfig, ProjectInfo, get_effective_tie_beam_dims
from models.result_model import ProjectResults


def test_dot11_boq_bbs_sync_under_5pct_with_basement_elevator_and_planted_col():
    """Sửa lỗi nhân đôi thép ngang giếng thang/hố pit & nhánh đai treo cột cấy -> BOQ vs BBS lệch < 5%."""
    st_sim = {}
    run_auto_test_6_steps(st_sim, scenario_key="basement_elev_3d")
    info = st_sim["project_info"]
    results = st_sim["results"]
    info.planted_columns = [
        PlantedColumnConfig(
            col_id="CC-1",
            transfer_story_index=0,
            end_story_index=2,
            beam_direction="X",
            axis_label=info.grid.y_labels[1],
            span_index=0,
            pos_ratio=0.5,
        )
    ]
    tb_res = design_all_transfer_systems(info, st_sim["building_analysis_3d"])
    ev_res = design_elevator_system(info)
    results.aux_results = list(results.aux_results or []) + [t.to_dict() for t in tb_res] + ([ev_res.to_dict()] if ev_res else [])

    boq_raw = aggregate_project_boq(info, results, BOQSettings())
    tb_b, tb_h = get_effective_tie_beam_dims(info)
    bbs_items = generate_project_bbs_items(info, results, tie_beam_b_mm=tb_b, tie_beam_h_mm=tb_h)
    boq_net = float(boq_raw.kpi["total_rebar_net_kg"])
    bbs_net = sum(float(it.total_weight_kg) for it in bbs_items)
    diff_pct = abs(bbs_net - boq_net) / max(boq_net, 1.0) * 100.0
    assert diff_pct < 5.0, f"BOQ ({boq_net:.1f}) vs BBS ({bbs_net:.1f}) lệch {diff_pct:.2f}% >= 5%"


def test_dot11_timoshenko_analytical_2d_and_3d_cantilever():
    """Kiểm chuẩn giải tích biến dạng cắt Timoshenko: dầm cao công-xôn u = PL³/(3EI) + PL/(κGA)."""
    L, P = 2.0, 100.0
    b_mm, h_mm, E_MPa = 250, 600, 30000.0
    A = 0.25 * 0.60
    I = 0.25 * (0.60 ** 3) / 12.0
    E = E_MPa * 1000.0
    G = E / (2.0 * 1.2)
    u_eb_th = (P * (L ** 3)) / (3.0 * E * I)
    u_sh_th = (P * L) / ((5.0 / 6.0) * G * A)

    # 2D cantilever
    n0 = FrameNode(0, 0.0, 0.0, "N0", (True, True, True))
    n1 = FrameNode(1, L, 0.0, "N1", (False, False, False))
    m_eb = FrameMember("B", 0, 1, "beam", "T1", b_mm, h_mm, E_MPa, use_timoshenko=False)
    m_tm = FrameMember("B", 0, 1, "beam", "T1", b_mm, h_mm, E_MPa, use_timoshenko=True)
    sol_eb = solve_frame_2d([n0, n1], [m_eb], {1: (0.0, -P, 0.0)}, {}, "EB")
    sol_tm = solve_frame_2d([n0, n1], [m_tm], {1: (0.0, -P, 0.0)}, {}, "TM")
    assert abs(abs(sol_eb.displacements[1][1]) - u_eb_th) / u_eb_th < 1e-4
    assert abs(abs(sol_tm.displacements[1][1]) - (u_eb_th + u_sh_th)) / (u_eb_th + u_sh_th) < 1e-4

    # 3D cantilever
    sig3 = inspect.signature(FrameNode3D)
    kw0 = {"id": 0, "x_m": 0.0, "y_m": 0.0, "z_m": 0.0, "restraints": (True,) * 6}
    kw1 = {"id": 1, "x_m": L, "y_m": 0.0, "z_m": 0.0, "restraints": (False,) * 6}
    if "label" in sig3.parameters:
        kw0["label"], kw1["label"] = "N0", "N1"
    if "level_idx" in sig3.parameters:
        kw0["level_idx"], kw1["level_idx"] = 0, 1
    m3_tm = FrameMember3D("B3", 0, 1, "beam", "T1", b_mm, h_mm, E_MPa, use_timoshenko=True)
    sol3 = solve_space_frame_3d([FrameNode3D(**kw0), FrameNode3D(**kw1)], [m3_tm], {1: (0.0, 0.0, -P, 0.0, 0.0, 0.0)}, {}, "TM3")
    assert abs(abs(sol3.displacements[1][2]) - (u_eb_th + u_sh_th)) / (u_eb_th + u_sh_th) < 1e-4
    assert sol3.equilibrium_err_kN < 1e-4


def test_dot11_toggles_default_off_and_all_three_advanced_features_on():
    """Mặc định cả 3 công tắc đều TẮT; khi BẬT chạy sạch Timoshenko+Nút cứng, RSA-CQC, Ổn định lật/trượt + Word/PDF."""
    info = ProjectInfo()
    assert info.enable_timoshenko_rigid_zones is False
    assert info.enable_seismic_rsa_cqc is False
    assert info.enable_global_stability_check is False

    layers = get_default_finishing_layers()
    r3_off = analyze_full_building_3d(info, layers, include_wind=True, use_wall_layout=True, rigid_diaphragm=True, include_seismic=True)
    assert not r3_off.rsa_analysis
    assert not r3_off.stability_summary

    # Bật cả 3 công tắc & kiểm tra lưu/nạp JSON giữ đúng trạng thái
    info.enable_timoshenko_rigid_zones = True
    info.rigid_zone_factor = 0.50
    info.enable_seismic_rsa_cqc = True
    info.rsa_combination_rule = "CQC"
    info.rsa_damping_ratio = 0.05
    info.enable_global_stability_check = True
    info.seismic.enabled = True

    info_reloaded = ProjectInfo.from_dict(info.to_dict())
    assert info_reloaded.enable_timoshenko_rigid_zones is True
    assert info_reloaded.rigid_zone_factor == 0.50
    assert info_reloaded.enable_seismic_rsa_cqc is True
    assert info_reloaded.rsa_combination_rule == "CQC"
    assert info_reloaded.enable_global_stability_check is True

    r2_on = analyze_full_building(info_reloaded, layers, include_wind=True, use_wall_layout=True, include_seismic=True)
    r3_on = analyze_full_building_3d(
        info_reloaded, layers, include_wind=True, use_wall_layout=True, rigid_diaphragm=True, res2d_ref=r2_on, include_seismic=True
    )
    # 1. Cân bằng tĩnh học 3D vẫn ~0 kN và vùng nút cứng (0.50) làm khung cứng hơn chút so với mặc định
    assert r3_on.space_frame_summary["max_equilibrium_err_kN"] < 0.05
    assert r3_on.space_frame_summary["timoshenko_rigid_zones"] is True
    assert r3_on.max_drift_x_mm != r3_off.max_drift_x_mm

    # 2. RSA – CQC: tổng khối lượng hữu hiệu >= 90%, chặn dưới 85% Fb_ELF, thuyết minh trích rõ TCVN 9386:2012 §4.3.3.3
    rsa = r3_on.rsa_analysis
    assert rsa.get("ok") is True
    assert rsa["mass_90_ok"] is True
    assert rsa["Vb_RSA_X_scaled_kN"] >= 0.85 * rsa["Vb_ELF_X_kN"] - 0.5
    assert "TCVN 9386:2012 §4.3.3.3" in rsa["memo_md"]
    rho = calc_cqc_correlation_matrix([10.0, 10.5, 25.0], zeta=0.05)
    assert abs(rho[0, 0] - 1.0) < 1e-9 and 0.4 < rho[0, 1] < 1.0 and rho[0, 2] < 0.1

    # 3. Ổn định Chống lật & Chống trượt tổng thể: đủ cả Gió & Động đất 2 phương X–Y + thuyết minh TCVN
    stab = r3_on.stability_summary
    assert stab.get("enabled") is True
    assert len(stab["cases"]) == 4  # Gió X/Y + Động đất X/Y
    assert stab["min_K_overturn"] > 0.0 and stab["min_K_slide"] > 0.0
    assert "TCVN 2737:2023" in stab["memo_md"] and "TCVN 9362:2012" in stab["memo_md"] and "TCVN 9386:2012" in stab["memo_md"]

    # 4. Xuất Word & PDF có đầy đủ các phụ mục nâng cao và không lỗi
    w_bytes = export_report_to_word_bytes(info_reloaded, ProjectResults(), building_analysis=r3_on, finishing_layers=layers)
    p_bytes = export_report_to_pdf_bytes(info_reloaded, ProjectResults(), building_analysis=r3_on, finishing_layers=layers)
    assert len(w_bytes) > 5000 and len(p_bytes) > 5000
