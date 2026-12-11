"""Bộ kiểm định Đợt 34: Nâng cấp chuyên sâu Bước 2 (Heatmap sàn, Tum đón gió thu hẹp, Tải tuyến BC, Nhóm tường, Gió vs Động đất, Đẩy nổi hầm & Tổ hợp)."""

from pathlib import Path

from core.analysis.load_transfer import build_full_load_transfer_report
from core.loads.dead_live_load import get_default_finishing_layers
from core.loads.wind_load import calc_story_effective_wind_width_m, calc_wind_loads_by_story
from models.project_model import ProjectInfo
from ui.components.p2_ground_loads import build_step2_payload
from ui.components.p2_pro_widgets import (
    apply_wall_batch_preset,
    calc_basement_earth_water_summary,
    calc_wind_xy_overturning_summary,
    plot_story_slab_load_heatmap,
)


def test_dot34_slab_heatmap_4side_balcony_and_custom_preset_ui():
    info = ProjectInfo(project_name="Heatmap 34")
    info.ensure_story_layouts()
    info.stories[0].front_cantilever_m = 1.2
    info.stories[0].left_cantilever_m = 0.8
    fig = plot_story_slab_load_heatmap(info, story_index=0, layers=get_default_finishing_layers(), dark_bg=True)
    assert len(fig.data) >= 4
    assert any("BC-LEFT" in str(a.text or "") for a in fig.layout.annotations)
    assert any("BC-FRONT" in str(a.text or "") for a in fig.layout.annotations)

    sw_src = Path("ui/components/p2_slab_wall_tabs.py").read_text(encoding="utf-8")
    assert "render_custom_preset_creator(" in sw_src
    assert "render_balcony_edge_load_control(" in sw_src
    assert "render_special_loads_pro_manager(" in sw_src
    w1_src = Path("ui/components/p1_wall_editor.py").read_text(encoding="utf-8")
    aux_w_src = Path("ui/components/struct_cad_editor/frontend/layer_aux_cad.js").read_text(encoding="utf-8")
    assert "[0, 100, 110, 150, 200, 220, 250]" in (sw_src + "\n" + w1_src + "\n" + aux_w_src)


def test_dot34_balcony_edge_line_load_syncs_to_load_transfer_and_payload():
    layers = get_default_finishing_layers()
    info0 = ProjectInfo(project_name="BC Edge 0")
    info0.ensure_story_layouts()
    info0.stories[0].front_cantilever_m = 1.2
    info0.balcony_railing_kN_m = 0.0
    rep0 = build_full_load_transfer_report(info0, finishing_layers=layers)

    info1 = ProjectInfo(project_name="BC Edge 2.2")
    info1.ensure_story_layouts()
    info1.stories[0].front_cantilever_m = 1.2
    info1.balcony_railing_kN_m = 2.2
    rep1 = build_full_load_transfer_report(info1, finishing_layers=layers)

    assert rep1.balance_ok is True
    assert rep1.total_source_std_kN > rep0.total_source_std_kN + 5.0
    p0 = build_step2_payload(info0, layers)
    p1 = build_step2_payload(info1, layers)
    assert p0["balcony_railing_kN_m"] == 0.0
    assert abs(p1["balcony_railing_kN_m"] - 2.2) < 1e-4


def test_dot34_wall_batch_preset_actions():
    info = ProjectInfo(project_name="Wall Batch 34")
    info.ensure_story_layouts()
    cnt_aac = apply_wall_batch_preset(info, 0, "perim_aac_200")
    assert cnt_aac > 0
    assert any(w.brick_type == "tuong_gach_nhe_aac" and w.thickness_mm == 200 for w in info.stories[0].walls)

    cnt_par = apply_wall_batch_preset(info, 3, "roof_parapet_11")
    assert cnt_par > 0
    assert any(abs(w.custom_height_m - 1.1) < 1e-4 and w.thickness_mm == 200 for w in info.stories[3].walls)


def test_dot34_tum_effective_wind_width_and_xy_overturning():
    # Nhà phố 1 nhịp X (5m), 3 nhịp Y (4m + 4m + 4m = 12m): Tầng 4 (Tum) chỉ xây nhịp giữa & sau, bỏ trống hoàn toàn nhịp trước (iy=0) và 2 cột trước (1-A, 2-A)
    info = ProjectInfo(project_name="Tum Wind 34")
    info.grid.x_spans_m = [5.0]
    info.grid.y_spans_m = [4.0, 4.0, 4.0]
    info.ensure_story_layouts()

    info.stories[3].bay_modes["0-0"] = "Trống"
    lay_t4 = info.get_story_column_layout(3)
    lay_t4["1-A"]["active"] = False
    lay_t4["2-A"]["active"] = False

    b_t1_x = calc_story_effective_wind_width_m(info, 0, direction="X")
    b_t4_x = calc_story_effective_wind_width_m(info, 3, direction="X")
    assert abs(b_t1_x - 12.0) < 1e-3
    assert abs(b_t4_x - 8.0) < 1e-3

    w_rows_x = calc_wind_loads_by_story(info, direction="X")
    assert abs(w_rows_x[0].effective_width_b_m - 12.0) < 1e-3
    assert abs(w_rows_x[3].effective_width_b_m - 8.0) < 1e-3

    wxy = calc_wind_xy_overturning_summary(info)
    assert wxy["Y"]["Vd_kN"] > 0.0 and wxy["Y"]["M_lat_kNm"] > 0.0
    assert wxy["X"]["Vd_kN"] > 0.0 and wxy["X"]["M_lat_kNm"] > 0.0


def test_dot34_basement_earth_water_uplift_and_seismic_phi_ui():
    info = ProjectInfo(project_name="Basement Uplift 34")
    info.basement.enabled = True
    info.basement.mode = "ham_chim"
    info.basement.buried_depth_m = 2.8
    info.soil.groundwater_depth_m = 1.0
    info.ensure_story_layouts()

    bm_s = calc_basement_earth_water_summary(info, total_dead_std_kN=3500.0)
    assert bm_s is not None
    assert bm_s["e0_bot_kPa"] > 20.0
    assert bm_s["pw_bot_kPa"] > 15.0
    assert bm_s["uplift_kN"] > 500.0
    assert bm_s["fs_uplift"] > 1.0

    eq_src = Path("ui/components/p2_seismic_tab.py").read_text(encoding="utf-8")
    assert 'key=f"p2_eq_phi_{ver}"' in eq_src
    assert "render_wind_vs_seismic_panel(" in eq_src

    tw_src = Path("ui/components/p2_transfer_wind_tabs.py").read_text(encoding="utf-8")
    assert "render_wind_xy_comparison_and_overturning(" in tw_src
    assert "render_step2_combos_and_basement_summary(" in tw_src
