"""Bộ kiểm chuẩn Đợt 9.1: Giải tích 3D FEM, Modal CM-CR & Khóa toàn bộ lỗi Mức 1 + Mức 2."""

import inspect
import math

from core.analysis.building_analysis import analyze_full_building
from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.analysis.space_frame_solver_3d import FrameMember3D, FrameNode3D, solve_space_frame_3d
from core.design.advanced_tcvn_checks import check_beam_sls_tcvn5574, check_column_biaxial_tcvn5574
from core.design.basement_design import design_basement_system
from core.design.beam_design import design_beam
from core.design.column_design import design_column_biaxial
from core.design.foundation_design import design_isolated_footing
from core.design.foundation_settlement_eccentric import design_eccentric_footing_and_strap_beam
from core.design.transfer_beam_design import design_planted_column_transfer
from core.loads.dead_live_load import get_default_finishing_layers
from core.loads.seismic_load import evaluate_capacity_design_dcm
from core.qa_qc_gatekeeper import evaluate_project_qa_qc
from models.project_model import PlantedColumnConfig, ProjectInfo
from models.result_model import ProjectResults


def _mk_node3d(nid: int, x: float, y: float, z: float, fixed: bool = False) -> FrameNode3D:
    restraints = (True, True, True, True, True, True) if fixed else (False, False, False, False, False, False)
    sig = inspect.signature(FrameNode3D)
    kwargs = {"id": nid, "x_m": x, "y_m": y, "z_m": z, "restraints": restraints}
    if "label" in sig.parameters:
        kwargs["label"] = f"N{nid}"
    if "level_idx" in sig.parameters:
        kwargs["level_idx"] = 0 if fixed else 1
    return FrameNode3D(**kwargs)


def test_3d_fem_analytical_benchmarks():
    """Kiểm chuẩn giải tích bộ giải FEM 3D: Dầm 2 đầu ngàm X/Y, Cột công-xôn, Xoắn St. Venant & Tải tập trung."""
    L, w = 6.0, 30.0
    # 1. Fixed-fixed beam along X & Y
    for axis_name, p1 in (("X", (L, 0.0, 0.0)), ("Y", (0.0, L, 0.0))):
        n0 = _mk_node3d(0, 0.0, 0.0, 0.0, fixed=True)
        n1 = _mk_node3d(1, p1[0], p1[1], p1[2], fixed=True)
        m = FrameMember3D(f"B-{axis_name}", 0, 1, "beam", "T1", 200, 400, 30000.0)
        sol = solve_space_frame_3d([n0, n1], [m], {}, {m.id: w}, f"BENCH-{axis_name}")
        mf = sol.member_forces[m.id]
        assert abs(mf.M_left_kNm - (-w * L * L / 12.0)) < 0.05
        assert abs(mf.M_right_kNm - (-w * L * L / 12.0)) < 0.05
        assert abs(mf.M_mid_max_kNm - (w * L * L / 24.0)) < 0.05
        assert abs(mf.V_max_abs_kN - (w * L / 2.0)) < 0.05
        assert sol.equilibrium_err_kN < 1e-4

    # 2. Pure Torsion on cantilever beam
    nt0 = _mk_node3d(0, 0.0, 0.0, 0.0, fixed=True)
    nt1 = _mk_node3d(1, 4.0, 0.0, 0.0, fixed=False)
    mt = FrameMember3D("BT", 0, 1, "beam", "T1", 200, 400, 30000.0)
    _, _, _, J_b = mt.section_properties()
    sol_t = solve_space_frame_3d([nt0, nt1], [mt], {1: (0.0, 0.0, 0.0, 15.0, 0.0, 0.0)}, {}, "BENCH-T")
    rx_th = 15.0 * 4.0 / (mt.G_kN_m2 * J_b)
    assert abs(sol_t.displacements[1][3] - rx_th) / rx_th < 1e-4
    assert abs(abs(sol_t.member_forces["BT"].T_kNm) - 15.0) < 1e-3

    # 3. Point load on fixed-fixed beam
    n0 = _mk_node3d(0, 0.0, 0.0, 0.0, fixed=True)
    n1 = _mk_node3d(1, L, 0.0, 0.0, fixed=True)
    mp = FrameMember3D("BP", 0, 1, "beam", "T1", 200, 400, 30000.0)
    sol_p = solve_space_frame_3d([n0, n1], [mp], {}, {"BP": 0.0}, "BENCH-P", member_point_loads={"BP": [(2.0, 60.0)]})
    mfp = sol_p.member_forces["BP"]
    assert abs(mfp.M_left_kNm - (-60.0 * 2.0 * 16.0 / 36.0)) < 0.05
    assert abs(mfp.M_right_kNm - (-60.0 * 4.0 * 4.0 / 36.0)) < 0.05
    assert sol_p.equilibrium_err_kN < 1e-4


def test_modal_3d_cr_shifts_toward_stiffer_edge():
    """Kiểm chứng dấu động học Tâm cứng (CR): làm cứng biên X=0 thì x_CR < x_CM."""
    info = ProjectInfo()
    info.seismic.enabled = True
    info.ensure_story_layouts()
    for st in info.stories:
        for xl in info.grid.x_labels:
            for yl in info.grid.y_labels:
                ax = f"{xl}-{yl}"
                st.column_sections[ax] = (400, 500) if xl == info.grid.x_labels[0] else (200, 200)
    r3 = analyze_full_building_3d(
        info, get_default_finishing_layers(), include_wind=True, use_wall_layout=True, rigid_diaphragm=True, include_seismic=True
    )
    mod = r3.modal_analysis
    assert mod.get("ok") is True
    assert mod.get("sum_UX_pct", 0.0) > 99.0
    assert mod.get("sum_UY_pct", 0.0) > 99.0
    row0 = mod["cm_cr_rows"][0]
    assert row0["x_CR_m"] < row0["x_CM_m"] - 0.15


def test_eccentric_footing_no_double_r0_multiplication():
    """Đảm bảo móng lệch tâm không nhân kép 1.2/1.5 lên R0 từ design_isolated_footing."""
    info = ProjectInfo()
    info.soil.soil_bearing_R0_kPa = 150.0
    fnd = design_isolated_footing(
        "M1", "A-1", 400.0, 480.0, 20.0, 200, 300, 150.0, 1.5, "B25", "CB400-V"
    ).to_dict()
    assert abs(fnd["R0_allow_kPa"] - 180.0) < 0.5  # 1.2 * 150
    strap = design_eccentric_footing_and_strap_beam(
        info=info, found_rec=fnd, eccentricity_m=0.50, strap_span_m=4.5, strap_b_mm=250, strap_h_mm=500
    )
    # Thuyết minh áp lực đều phải so với R0=150.0 kPa, không phải 180.0 kPa
    assert "R₀ = 150.0 kPa" in strap["with_strap_desc"]


def test_basement_uplift_factor_and_3d_gwl_sync():
    """Kiểm tra hệ số đẩy ngược bản đáy (1.10*pw - 0.90*g) & đồng bộ áp lực nước ngầm vào FEM 3D."""
    info = ProjectInfo()
    info.basement.enabled = True
    info.basement.mode = "ham_chim"
    info.basement.buried_depth_m = 2.6
    info.basement.clear_height_m = 2.6
    info.soil.groundwater_depth_m = 0.5
    if hasattr(info, "sync_substructure_with_grid"):
        info.sync_substructure_with_grid()

    bm = design_basement_system(info, groundwater_depth_m=0.5)
    assert bm.water_head_wall_m > 1.5

    # FEM 3D phải có phản lực đỉnh vách lớn hơn rõ rệt khi MNN cao (0.5m) so với đất khô (10.0m)
    layers = get_default_finishing_layers()
    r3_wet = analyze_full_building_3d(info, layers, include_wind=False, use_wall_layout=True, rigid_diaphragm=True)
    info.soil.groundwater_depth_m = 10.0
    r3_dry = analyze_full_building_3d(info, layers, include_wind=False, use_wall_layout=True, rigid_diaphragm=True)
    assert r3_wet.space_frame_summary["max_equilibrium_err_kN"] < 0.05
    # Đo trực tiếp tổng lực ngang đẩy vào mặt biên x=0 tại cốt nắp hầm (level 0) trong ULS-1 & ULS-6X (tiêu chuẩn)
    def _l0_earth_fx(r3_obj, combo_code: str = "ULS-1") -> float:
        sf = r3_obj.space_frame_model
        nodes_l0_x0 = [n.id for n in sf["nodes"] if n.level_idx == 0 and abs(n.x_m - info.grid.x_coords_m[0]) < 1e-4]
        n_map = sf["combo_nodal_loads"][combo_code]
        return sum(float(n_map[nid][0]) for nid in nodes_l0_x0)

    # Vách ngàm đáy – khớp đỉnh: nước ngầm z_w=0.5m làm tăng phản lực đỉnh nắp hầm rõ rệt (~+22.9 kN, +11%)
    assert _l0_earth_fx(r3_wet, "ULS-1") > _l0_earth_fx(r3_dry, "ULS-1") + 15.0


def test_column_tension_and_beam_sls_gamma_n_invariance():
    """Kiểm tra cột kéo N<0 không bị ép về 0 ở check_column_biaxial & SLS dầm khử đúng gamma_n."""
    # 1. Cột chịu kéo lớn vượt khả năng chịu kéo của thép phải bị check_column_biaxial báo FAIL
    col_tens = {
        "col_id": "C-TENS",
        "story_name": "Tầng 1",
        "b_mm": 200,
        "h_mm": 300,
        "height_m": 3.4,
        "rebar_count": 4,
        "rebar_diam_mm": 16,
        "N_design_kN": -380.0,  # vượt N_t0 = -804.2 * 350 / 1000 = -281.5 kN
        "Mx_max_kNm": 25.0,
        "My_max_kNm": 10.0,
    }
    bx = check_column_biaxial_tcvn5574(col_tens, "B25", "CB400-V")
    assert bx["N_d_kN"] == -380.0
    assert bx["ok"] is False

    # 2. Cột nén lệch tâm đồng bộ thiết kế vs kiểm tra xiên (không mâu thuẫn cực đoan)
    c_des = design_column_biaxial("C-SYNC", "Tầng 1", 3.4, 200, 350, [(850.0, 35.0, 20.0)], "B25", "CB400-V").to_dict()
    c_des["Mx_max_kNm"] = 35.0
    c_des["My_max_kNm"] = 20.0
    bx_s = check_column_biaxial_tcvn5574(c_des, "B25", "CB400-V")
    assert abs(bx_s["eta_y"] - c_des["eta_factor"]) < 0.45

    # 3. Dầm SLS khử đúng gamma_n (C3=1.15 với M*1.15 phải ra khe nứt & võng giống C2=1.00)
    b_c2 = design_beam("D1", "Tầng 1", 4.5, 200, 400, 60.0, 45.0, 60.0, 80.0, "B25", "CB400-V", "CB240-T").to_dict()
    b_c3 = dict(b_c2)
    b_c3["top_left"] = {**b_c2["top_left"], "moment_kNm": 60.0 * 1.15}
    b_c3["bot_mid"] = {**b_c2["bot_mid"], "moment_kNm": 45.0 * 1.15}
    b_c3["top_right"] = {**b_c2["top_right"], "moment_kNm": 60.0 * 1.15}
    sls2 = check_beam_sls_tcvn5574(b_c2, "B25", "CB400-V", gamma_n=1.0)
    sls3 = check_beam_sls_tcvn5574(b_c3, "B25", "CB400-V", gamma_n=1.15)
    assert abs(sls2["a_crc_long_max_mm"] - sls3["a_crc_long_max_mm"]) < 1e-3
    assert abs(sls2["f_long_mm"] - sls3["f_long_mm"]) < 0.02


def test_seismic_pdelta_amplification_and_dcm_edge_joint():
    """Kiểm tra khuếch đại P-Delta vào EQ-1..4 & phân biệt nút biên/giữa trong DCM."""
    info = ProjectInfo()
    info.seismic.enabled = True
    info.seismic.agR_g = 0.0806
    layers = get_default_finishing_layers()
    r2 = analyze_full_building(info, layers, include_wind=True, use_wall_layout=True, include_seismic=True)
    r3 = analyze_full_building_3d(info, layers, include_wind=True, use_wall_layout=True, rigid_diaphragm=True, res2d_ref=r2, include_seismic=True)
    amp_x = float(r3.seismic_summary.get("pdelta_amp_X", 1.0))
    sol_eq1x = r3.space_frame_model["combo_solutions"]["EQ-1X"]
    # Lực cắt đáy EQ-1X phải bằng amp_x * Fb_X + 0.3 * amp_y * Fb_Y (trong sai số phương X)
    fb_x = float(r3.seismic_summary["Fb_X_kN"])
    assert abs(abs(sol_eq1x.total_base_Rx_kN) - fb_x * amp_x) < 1.5

    # Kiểm tra DCM: nút biên khung 1 nhịp phương X chỉ tính 1 đầu dầm, không nhân đôi
    bm_x = design_beam("DC-1(A-B)-T1", "Tầng 1", 4.5, 200, 400, 50.0, 35.0, 50.0, 70.0, "B25", "CB400-V", "CB240-T").to_dict()
    bm_x["beam_type"] = "Dầm chính"
    col_t1 = {"col_id": "C-A1-T1", "story_name": "Tầng 1", "axis_label": "A-1", "b_mm": 220, "h_mm": 350, "height_m": 3.8, "rebar_count": 6, "rebar_diam_mm": 18, "N_design_kN": 450.0}
    col_t2 = {"col_id": "C-A1-T2", "story_name": "Tầng 2", "axis_label": "A-1", "b_mm": 220, "h_mm": 350, "height_m": 3.4, "rebar_count": 6, "rebar_diam_mm": 18, "N_design_kN": 320.0}
    dcm = evaluate_capacity_design_dcm(info, [bm_x], [col_t1, col_t2], full_res=r3)
    assert len(dcm["scwb_rows"]) >= 1
    assert dcm["scwb_rows"][0]["sum_MRb_kNm"] < 140.0  # 1 đầu dầm biên (không nhân đôi ~200+)


def test_transfer_beam_gamma_n_and_qa_qc_and_linux_fonts():
    """Kiểm tra gamma_n cột cấy, QA/QC crack_ok & kiểm tra đường dẫn font Linux của report_figures."""
    info = ProjectInfo()
    pc = PlantedColumnConfig(col_id="CC-1", transfer_story_index=0, end_story_index=2, beam_direction="X", axis_label="2", span_index=0, pos_ratio=0.5)
    info.planted_columns = [pc]
    info.importance_class = "C2 (Nhà ở dân dụng tiêu chuẩn < 7 tầng)"
    tb_c2 = design_planted_column_transfer(info, pc)
    info.importance_class = "C3 (Công trình quan trọng đặc biệt)"
    tb_c3 = design_planted_column_transfer(info, pc)
    assert tb_c2 is not None and tb_c3 is not None
    assert abs((tb_c3.P_total_des_kN / tb_c2.P_total_des_kN) - 1.15) < 0.01

    # QA/QC phải bắt lỗi khi ô sàn vượt khe nứt (crack_ok=False) dù võng & ULS vẫn ĐẠT
    res = ProjectResults()
    res.slab_results = [{"panel_id": "S1", "overall_status": "CẢNH BÁO (Vượt nứt a_crc)", "est_deflection_mm": 5.0, "allow_deflection_mm": 15.0, "crack_ok": False}]
    res.beam_results = [design_beam("D1", "Tầng 1", 4.0, 200, 400, 40.0, 30.0, 40.0, 50.0, "B25", "CB400-V", "CB240-T").to_dict()]
    res.column_results = [{"col_id": "C1", "story_name": "Tầng 1", "b_mm": 220, "h_mm": 300, "height_m": 3.4, "rebar_count": 4, "rebar_diam_mm": 16, "N_design_kN": 300.0, "Mx_max_kNm": 15.0, "My_max_kNm": 10.0, "overall_status": "ĐẠT"}]
    res.foundation_results = [design_isolated_footing("M1", "A-1", 300.0, 360.0, 15.0, 220, 300, 180.0, 1.5, "B25", "CB400-V").to_dict()]
    qa = evaluate_project_qa_qc(info, res)
    qc04 = next(c for c in qa["checks"] if c["code"] == "QC-04")
    assert qc04["status"] == "FAIL"

    # Kiểm tra report_figures.py đã có đường dẫn font Linux cho Streamlit Cloud / Docker
    rf_src = (inspect.getsource(__import__("exporters.report_figures", fromlist=["_load_font"])._load_font))
    assert "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf" in rf_src


def test_dot92_scope_disclaimer_and_sidebar_seismic_guide():
    """Kiểm tra Tuyên bố phạm vi/miễn trừ trách nhiệm & Sổ tay Sidebar đã cập nhật Động đất/Modal."""
    from core.technical_scope import (
        GUIDE_6_STEPS_MD,
        TECHNICAL_SCOPE_DISCLAIMER_MD,
        TECHNICAL_SCOPE_DISCLAIMER_PLAIN,
    )

    assert "TCVN 9386:2012" in GUIDE_6_STEPS_MD
    assert "Modal Eigenvalue 3D" in GUIDE_6_STEPS_MD
    assert "DCM" in GUIDE_6_STEPS_MD and "CM – Tâm cứng CR" in GUIDE_6_STEPS_MD
    assert "vach_btct" in TECHNICAL_SCOPE_DISCLAIMER_MD
    assert "kỹ sư chủ trì" in TECHNICAL_SCOPE_DISCLAIMER_MD.lower()
    assert "vach_btct" in TECHNICAL_SCOPE_DISCLAIMER_PLAIN


def test_dot92_slab_deflection_uses_cracked_curvature_section823():
    """Kiểm tra độ võng sàn dùng độ cứng hiệu dụng D_eff theo §8.2.3 (sàn mỏng nứt có D_eff thấp hơn đáng kể)."""
    from core.design.slab_design import design_slab_panel
    from models.geometry_model import SlabPanel

    p_uncr = SlabPanel(id="S-OK", story_name="T2", lx_m=3.6, ly_m=4.0, thickness_mm=130, usage="A1_PHONG_O", edge_condition="4_ngam")
    r_uncr = design_slab_panel(p_uncr, "B25", "CB300-V")
    assert r_uncr.D_eff_kNm2 > 0.0
    assert "8.2.3" in r_uncr.deflection_method
    assert r_uncr.deflection_ok is True

    p_cr = SlabPanel(id="S-THIN", story_name="T2", lx_m=4.6, ly_m=5.0, thickness_mm=90, usage="A1_PHONG_O", edge_condition="4_khop")
    r_cr = design_slab_panel(p_cr, "B20", "CB300-V", extra_dead_kN_m2=5.0)
    assert r_cr.D_eff_kNm2 > 0.0
    assert r_cr.D_eff_kNm2 < r_uncr.D_eff_kNm2
    assert r_cr.est_deflection_mm > r_uncr.est_deflection_mm * 2.0


def test_dot92_pile_cap_net_flexure_group_check_and_settlement_outer_face():
    """Kiểm tra đài cọc tinh chỉnh (nhóm cọc vào all_ok, lún theo mép ngoài hàng cọc, nhãn FS_eff SPT)."""
    from core.design.foundation_design import design_pile_cap
    from core.design.foundation_settlement_eccentric import calc_foundation_settlement_tcvn9362
    from core.geotech_soil import calc_pile_capacity_spt, get_default_geotech_layers

    cap = design_pile_cap("MC-T92", "A-1", 800.0, 960.0, 35.0, 250, 300, 250, 380.0, 1.5, "B25", "CB400-V")
    assert cap.pile_group_ok is True
    assert cap.overall_status == "ĐẠT"

    info = ProjectInfo()
    info.soil.foundation_type = "Móng cọc ép"
    info.soil.geotech_layers = get_default_geotech_layers(soft_soil=True)
    settle = calc_foundation_settlement_tcvn9362(info, cap.to_dict(), s_allow_mm=80.0)
    assert "mép ngoài hàng cọc" in settle["memo_md"]
    assert settle["L_eff_m"] > 0.0 and settle["S_total_mm"] > 0.0

    spt_res = calc_pile_capacity_spt(
        info.soil.geotech_layers, df_m=1.5, pile_len_m=14.0, pile_sec_mm=250, safety_factor=2.5,
        importance_class="C3 (Công trình quan trọng đặc biệt)",
    )
    assert "FS_0" in spt_res["memo_md"] and "1.15" in spt_res["memo_md"]
