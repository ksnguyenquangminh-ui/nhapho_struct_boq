"""Bộ kiểm định Đợt 33: Đồng bộ Bước 2 (BC 4 phía, cột ma phần ngầm, công-xôn dồn 100% về cột ngàm, cache 2D, gió bán hầm & tối ưu động đất)."""

from pathlib import Path

from core.analysis.load_transfer import build_full_load_transfer_report
from core.loads.dead_live_load import get_default_finishing_layers
from core.loads.wind_load import calc_semi_basement_wind_load
from models.project_model import ProjectInfo, SpecialLoadItem
from models.project_submodels import SlabLoadConfig
from ui.components.p2_ground_loads import compute_substructure_nodal_loads


def test_dot33_req1_4side_balcony_special_loads_and_ui():
    src_ui = Path("ui/components/p2_slab_wall_tabs.py").read_text(encoding="utf-8")
    assert '"BC-LEFT"' in src_ui and '"BC-RIGHT"' in src_ui
    assert '["BC-FRONT", "BC-REAR", "BC-LEFT", "BC-RIGHT"]' in src_ui

    info = ProjectInfo(project_name="Test BC 4 Phía 33")
    info.ensure_story_layouts()
    st0 = info.stories[0]
    st0.left_cantilever_m = 1.0
    st0.right_cantilever_m = 1.0
    st0.bay_loads["BC-LEFT"] = SlabLoadConfig(extra_dead_kN_m2=1.5)
    info.special_loads.append(
        SpecialLoadItem(load_id="SP-L1", name="Bồn hoa hông trái", story_index=0, bay_key="BC-LEFT", gk_kN=10.0, qk_kN=2.0)
    )
    rep = build_full_load_transfer_report(info, finishing_layers=get_default_finishing_layers())
    assert rep.balance_ok is True
    assert abs(rep.balance_err_des_kN) < 0.2
    assert any(s.bay_key == "BC-LEFT" for s in rep.slab_items)
    assert any(s.bay_key == "BC-RIGHT" for s in rep.slab_items)


def test_dot33_req2_no_ghost_column_selfweight_in_substructure():
    layers = get_default_finishing_layers()
    info_full = ProjectInfo(project_name="Full Cols 33")
    info_full.ensure_story_layouts()
    sub_full = compute_substructure_nodal_loads(info_full, finishing_layers=layers, gamma_n=1.0)

    info_cut = ProjectInfo(project_name="Cut Col 33")
    info_cut.ensure_story_layouts()
    info_cut.get_story_column_layout(0)["1-A"]["active"] = False
    sub_cut = compute_substructure_nodal_loads(info_cut, finishing_layers=layers, gamma_n=1.0)

    assert sub_cut["tot_neck_sw_std"] < sub_full["tot_neck_sw_std"] - 0.5

    # Trường hợp bật Tầng hầm & bỏ cột tầng hầm 1-A
    info_bm_full = ProjectInfo(project_name="BM Full 33")
    info_bm_full.basement.enabled = True
    info_bm_full.ensure_story_layouts()
    bm_full = compute_substructure_nodal_loads(info_bm_full, finishing_layers=layers, gamma_n=1.0)

    info_bm_cut = ProjectInfo(project_name="BM Cut 33")
    info_bm_cut.basement.enabled = True
    info_bm_cut.ensure_story_layouts()
    info_bm_cut.get_story_column_layout(-1)["1-A"]["active"] = False
    bm_cut = compute_substructure_nodal_loads(info_bm_cut, finishing_layers=layers, gamma_n=1.0)
    assert bm_cut["tot_neck_sw_std"] < bm_full["tot_neck_sw_std"] - 1.0


def test_dot33_req3_cantilever_tip_load_goes_100pct_to_root_column():
    # Lưới 1 nhịp X (4m), 2 nhịp Y (4m + 1.5m): ở Tầng 4 bỏ 2 cột đầu mút 1-C, 2-C -> BY-1-1 & BY-2-1 là công-xôn vươn 1.5m ngàm vào 1-B, 2-B
    info = ProjectInfo(project_name="Cantilever Load 33")
    info.grid.x_spans_m = [4.0]
    info.grid.y_spans_m = [4.0, 1.5]
    info.ensure_story_layouts()

    lay_t4 = info.get_story_column_layout(3)
    lay_t4["1-C"]["active"] = False
    lay_t4["2-C"]["active"] = False
    # Tắt dầm ngang đầu mút BX-C-0 và ô sàn 0-0 để cô lập tải nhịp công-xôn 0-1
    for bm in info.stories[3].beams:
        if bm.beam_id in ("BX-C-0", "BX-A-0", "BY-1-0", "BY-2-0"):
            bm.active = False
    info.stories[3].bay_modes["0-0"] = "Trống"

    rep = build_full_load_transfer_report(info, finishing_layers=get_default_finishing_layers())
    assert rep.balance_ok is True
    assert abs(rep.balance_err_des_kN) < 0.2

    t4_cols = {c.axis_id: c for c in rep.column_story_items if c.story_index == 3}
    # Toàn bộ tải công-xôn (trên BY-1-1, BY-2-1, BX-B-0 và sàn 0-1) phải dồn vào cột ngàm 1-B & 2-B, KHÔNG rò sang cột 1-A & 2-A phía sau
    assert t4_cols["1-A"].from_beams_dead_des_kN == 0.0
    assert t4_cols["2-A"].from_beams_dead_des_kN == 0.0
    assert t4_cols["1-B"].from_beams_dead_des_kN > 5.0
    assert t4_cols["2-B"].from_beams_dead_des_kN > 5.0


def test_dot33_req4_wind_semi_basement_cache_fix_and_seismic_perf():
    tw_src = Path("ui/components/p2_transfer_wind_tabs.py").read_text(encoding="utf-8")
    assert 'getattr(report, "total_des_kN"' not in tw_src
    assert 'getattr(report, "total_source_des_kN"' in tw_src
    assert "calc_semi_basement_wind_load(" in tw_src
    assert "Chiều cao tường chắn mái / lan can sân thượng (m)" in tw_src
    assert "validate_project_topology" in tw_src

    eq_src = Path("ui/components/p2_seismic_tab.py").read_text(encoding="utf-8")
    assert eq_src.count("calc_seismic_loads_by_story(") == 2
    assert "eq_y.base_shear_Fb_kN" in eq_src

    info_bm = ProjectInfo(project_name="Semi Basement Wind 33")
    info_bm.basement.enabled = True
    info_bm.basement.mode = "ban_ham"
    info_bm.basement.clear_height_m = 2.6
    info_bm.basement.buried_depth_m = 1.4
    bm_w = calc_semi_basement_wind_load(info_bm, direction="Y")
    assert bm_w is not None and bm_w.force_d_kN > 0.0
