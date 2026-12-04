"""Bộ kiểm định Đợt 35: Vá lỗi lõi FEM 2D/3D cho Tầng Tum bỏ biên, Diaphragm nút cô lập, tải mép ban công, cache & đồng bộ Bước 3."""

from pathlib import Path

from core.analysis.building_analysis import analyze_full_building
from core.analysis.compare_2d_3d import compare_2d_vs_3d_analysis
from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.loads.dead_live_load import get_default_finishing_layers
from core.loads.wind_load import calc_wind_loads_by_story
from models.project_model import ProjectInfo


def test_dot35_tum_removed_front_bay_preserves_wind_and_clean_3d_diaphragm():
    # Nhà phố 1 nhịp X (4.5m), 3 nhịp Y (4m + 4m + 4m): Tầng 4 (Tum) bỏ hoàn toàn khoang trước (cột 1-A, 2-A + dầm BX-A-0, BY-1-0, BY-2-0 + sàn 0-0)
    info = ProjectInfo(project_name="Tum Wind & Diaphragm 35")
    info.grid.x_spans_m = [4.5]
    info.grid.y_spans_m = [4.0, 4.0, 4.0]
    info.ensure_story_layouts()
    layers = get_default_finishing_layers()

    lay_t4 = info.get_story_column_layout(3)
    lay_t4["1-A"]["active"] = False
    lay_t4["2-A"]["active"] = False
    info.stories[3].bay_modes["0-0"] = "Trống"
    for bm in info.stories[3].beams:
        if bm.beam_id in ("BX-A-0", "BY-1-0", "BY-2-0"):
            bm.active = False

    res2d = analyze_full_building(info, finishing_layers=layers, include_wind=True)
    res3d = analyze_full_building_3d(info, finishing_layers=layers, include_wind=True, rigid_diaphragm=True, res2d_ref=res2d)

    # Bảo toàn lực tổng thể 3D & cân bằng ΣF = 0 dù Tầng 4 có 2 nút cô lập ở trục A
    sp = res3d.space_frame_summary or {}
    assert float(sp.get("max_equilibrium_err_kN", 99.0)) < 0.25
    assert res3d.lt_vs_fem_diff_pct <= 1.0

    # Lực cắt đáy gió phương Y trong 3D phải khớp 100% tổng lực gió từng tầng (không bị rơi lực gió tầng Tum vào nút cô lập trục A)
    expected_wy_d = sum(r.force_k_kN * 2.1 for r in calc_wind_loads_by_story(info, direction="Y", gust_factor_Gf=info.wind_gf, parapet_height_m=info.parapet_height_m))
    sf_m = res3d.space_frame_model or {}
    wy_sol = (sf_m.get("combo_solutions") or {}).get("ULS-4Y")
    assert wy_sol is not None
    assert abs(abs(float(wy_sol.total_base_Ry_kN)) - expected_wy_d) < 1.0

    # Tỷ số xoắn tầng 3D không bị thổi phồng giả bởi nút cô lập có chuyển vị 0
    assert float(sp.get("torsion_ratio_y", 99.0)) < 1.25
    assert res2d.max_drift_y_mm > 0.0 and res3d.max_drift_y_mm > 0.0

    # Bộ khuyến nghị 2D vs 3D phải nhận diện công trình có cột bỏ không đều giữa các tầng -> ưu tiên 3D
    comp = compare_2d_vs_3d_analysis(info, res2d, res3d)
    assert comp.recommended_mode == "3D"


def test_dot35_balcony_edge_load_flows_into_fem_2d_and_3d():
    layers = get_default_finishing_layers()
    info0 = ProjectInfo(project_name="BC FEM 0")
    info0.ensure_story_layouts()
    info0.stories[0].front_cantilever_m = 1.2
    info0.balcony_railing_kN_m = 0.0
    r0 = analyze_full_building(info0, finishing_layers=layers, include_wind=False)

    info1 = ProjectInfo(project_name="BC FEM 3.0")
    info1.ensure_story_layouts()
    info1.stories[0].front_cantilever_m = 1.2
    info1.balcony_railing_kN_m = 3.0
    r1 = analyze_full_building(info1, finishing_layers=layers, include_wind=False)

    assert r1.total_fem_base_N_uls1_x_kN > r0.total_fem_base_N_uls1_x_kN + 10.0
    assert r1.lt_vs_fem_diff_pct <= 1.0


def test_dot35_step3_ui_caches_topology_and_6_advanced_toggles():
    p3_main = Path("ui/pages/p3_analysis.py").read_text(encoding="utf-8")
    assert "validate_project_topology" in p3_main
    assert '"include_seismic": bool(include_seismic)' in p3_main
    assert '"adv_opts": list(_adv_tuple)' in p3_main

    p3_adv = Path("ui/components/p3_advanced_panel.py").read_text(encoding="utf-8")
    assert "bool(en_ecc), bool(en_sc3d), bool(en_ssi)" in p3_adv

    p3_pv = Path("ui/components/p3_preview_and_helpers.py").read_text(encoding="utf-8")
    assert 'tuple((st.session_state.get("_p3_solved_opts") or ())[:3])' in p3_pv
    assert '"EQ-1":' in p3_pv

    p3_sf = Path("ui/components/p3_space_frame_tab.py").read_text(encoding="utf-8")
    assert 'getattr(res3d, "all_beams"' not in p3_sf
    assert 'getattr(res3d, "all_beam_envelopes", None)' in p3_sf
    assert "p3_3d_btn_auto_upsize_drift_" in p3_sf
    assert "_bm_role_map_3d = {}" in p3_sf
