"""Kiểm thử Gói Nâng cấp Nhóm B: Bản đồ 3D kiểm tra Đạt / Sát ngưỡng / Không đạt trên Three.js."""

from core.analysis.building_analysis import analyze_full_building
from core.design.beam_design import design_beam
from core.design.column_design import design_column
from core.design.slab_design import design_slab_panel
from core.design.status_map_3d import enrich_3d_catalog_with_design_results
from core.loads.dead_live_load import get_default_finishing_layers
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.components.model_3d_viewer import _build_scene_core, build_interactive_3d_html
from ui.pages.p1_project_setup import _resize_stories_count
from ui.pages.p4_rebar_design import _autogenerate_slabs_with_keys


def test_b1_3d_status_map_enriches_catalog_and_renders_threejs_controls():
    info = ProjectInfo(project_name="Test 3D Status Map")
    _resize_stories_count(info, 5)
    info.ensure_story_layouts(force_reset=False)
    layers = get_default_finishing_layers()
    full_res = analyze_full_building(info, finishing_layers=layers)

    results = ProjectResults()
    slabs, _ = _autogenerate_slabs_with_keys(info)
    for sp in slabs:
        results.slab_results.append(
            design_slab_panel(sp, info.materials.concrete_grade, info.materials.slab_rebar_grade, layers).to_dict()
        )
    for b_env in full_res.all_beam_envelopes:
        br = design_beam(
            b_env.member_id, b_env.story_name, b_env.span_m, b_env.b_mm, b_env.h_mm,
            b_env.M_left_neg_kNm, b_env.M_mid_pos_kNm, b_env.M_right_neg_kNm, b_env.V_max_kN,
            info.materials.concrete_grade, info.materials.main_rebar_grade, info.materials.stirrup_rebar_grade,
            M_left_pos_kNm=b_env.M_left_pos_kNm, M_right_pos_kNm=b_env.M_right_pos_kNm,
        ).to_dict()
        br["beam_type"] = b_env.beam_type
        results.beam_results.append(br)
    for c_env in full_res.all_column_envelopes:
        pairs = [
            (float(c_env.N_max_kN), float(getattr(c_env, "M_corr_Nmax_kNm", c_env.M_max_kNm))),
            (float(getattr(c_env, "N_corr_Mmax_kN", c_env.N_max_kN)), float(c_env.M_max_kNm)),
        ]
        cr = design_column(
            c_env.member_id, c_env.story_name, float(getattr(c_env, "height_m", 3.4)),
            c_env.b_mm, c_env.h_mm, pairs, info.materials.concrete_grade, info.materials.main_rebar_grade,
        ).to_dict()
        cr["axis_label"] = c_env.axis_label
        results.column_results.append(cr)

    fig_3d, catalog, scene_payload = _build_scene_core(info, dark_bg=True)
    stats = enrich_3d_catalog_with_design_results(info, catalog, results)

    assert stats["has_design"] is True
    assert stats["pass"] > 20
    # Mô hình 5 tầng độc lập cột 200x300 có cột C1-C-T1 vượt hàm lượng -> phải hiện màu đỏ FAIL trên 3D
    assert stats["fail"] >= 1
    col_c1 = next(el for el in catalog if el["name"] == "Cột C1-C-T1")
    assert col_c1["check_status"] == "FAIL"
    assert "Ø" in col_c1["rebar_summary"]
    assert "μ =" in col_c1["check_metric"]

    # Sàn Tầng Mái phải khớp được trạng thái PASS
    roof_slabs = [el for el in catalog if el["group"] == "slab" and "Tầng Mái" in el["name"]]
    assert roof_slabs and all(el["check_status"] == "PASS" for el in roof_slabs)

    # HTML Three.js có đầy đủ nút chuyển chế độ màu, bộ vật liệu statusMats & bảng thông số thép
    scene_payload["status_stats"] = stats
    scene_payload["default_color_mode"] = "status"
    html_3d = build_interactive_3d_html(fig_3d, catalog, dark_bg=True, scene_payload=scene_payload)
    assert "btnModeStatus" in html_3d
    assert "statusMats" in html_3d
    assert "applyColorMode" in html_3d
    assert "Cốt thép bố trí (Bước 4)" in html_3d
