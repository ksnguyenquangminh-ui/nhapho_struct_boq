"""Kiểm thử: Sàn nền Tầng 1 trong 3D, Click cấu kiện 3D trả đúng bảng thông tin & Hướng dẫn quy ước 5 tầng + Tầng Mái."""

from models.project_model import ProjectInfo, get_story_slab_level_name
from ui.components.model_3d_viewer import (
    build_building_3d_model_with_catalog,
    build_interactive_3d_html,
    find_clicked_3d_element,
)
from ui.components.sidebar import STEP_GUIDES, STEPS
from ui.pages.p1_project_setup import _resize_stories_count


def test_3d_has_ground_slab_t1_and_click_lookup_works_for_all_types():
    info = ProjectInfo()
    _resize_stories_count(info, 5)
    info.soil.foundation_neck_height_m = 1.0
    info.ensure_story_layouts(force_reset=False)

    # Quy ước 5 tầng -> các mặt bằng Dầm–Sàn đỉnh tầng gồm Tầng 2, Tầng 3, Tầng 4, Tầng 5, Tầng Mái
    lvls = [get_story_slab_level_name(info.stories, i) for i in range(len(info.stories))]
    assert lvls == ["Tầng 2", "Tầng 3", "Tầng 4", "Tầng 5", "Tầng Mái"]

    fig, catalog = build_building_3d_model_with_catalog(info, show_slabs=True, show_beams=True, show_columns=True, show_foundations=True)

    # 1. Phải có trace Bản sàn nền Tầng 1 (±0.00) với cao độ z nằm trong [-0.10, 0.00]
    s1_tr = next(t for t in fig.data if "Bản sàn nền Tầng 1" in str(t.name))
    assert abs(max(s1_tr.z) - 0.0) < 1e-4
    assert abs(min(s1_tr.z) - (-0.10)) < 1e-4

    # 2. Danh mục cấu kiện 3D có đủ: Sàn nền T1, Sàn Tầng Mái, Dầm Tầng Mái, Cột, Cổ móng, Đà kiềng, Móng
    cats = {el["category"] for el in catalog}
    assert any("sàn nền tầng 1" in c.lower() for c in cats)
    assert any("Sàn Mái" in c for c in cats)
    assert any("Cột BTCT" in c for c in cats)
    assert any("Cổ móng" in c for c in cats)
    assert any(("Giằng móng" in c) or ("Đà kiềng" in c) for c in cats)
    assert any("Hệ Móng" in c for c in cats)

    # 3. Click bằng customdata (trên điểm tâm cấu kiện) trả về đúng cấu kiện
    roof_slab_idx = next(i for i, el in enumerate(catalog) if "Tầng Mái" in el["level"] and "Sàn" in el["name"])
    picked_by_cd = find_clicked_3d_element(catalog, {"customdata": roof_slab_idx})
    assert picked_by_cd is not None and picked_by_cd["uid"] == catalog[roof_slab_idx]["uid"]

    # 4. Click trực tiếp theo tọa độ 3D (x, y, z) trên bề mặt khối Mesh3d của Sàn nền Tầng 1 trả đúng cấu kiện
    s1_el = next(el for el in catalog if el["uid"].startswith("SLAB-T1-"))
    picked_by_xyz = find_clicked_3d_element(catalog, {"x": s1_el["cx"], "y": s1_el["cy"], "z": -0.02})
    assert picked_by_xyz is not None and picked_by_xyz["uid"] == s1_el["uid"]


def test_step1_guide_explicitly_mentions_5_stories_plus_roof():
    g0 = STEP_GUIDES[STEPS[0]]["goal"]
    assert "Tầng 1, Tầng 2, Tầng 3, Tầng 4, Tầng 5 + Tầng Mái" in g0


def test_interactive_3d_html_contains_plotly_click_and_element_catalog():
    info = ProjectInfo()
    info.ensure_story_layouts(force_reset=True)
    fig, catalog = build_building_3d_model_with_catalog(info)
    html = build_interactive_3d_html(fig, catalog, dark_bg=True, chart_height=530)
    assert "THREE.Raycaster" in html
    assert "Thông tin chi tiết cấu kiện" in html
    assert "Sàn nền Tầng 1" in html
    assert "Tầng Mái" in html


def test_3d_performance_defaults_and_o1_box_uid_mapping():
    info = ProjectInfo()
    info.ensure_story_layouts(force_reset=True)
    fig, catalog = build_building_3d_model_with_catalog(info)

    # Mặc định tắt khung dây nặng & điểm tâm thừa; các khối đặc dùng opacity=1.0
    groups = [getattr(t, "meta", {}).get("group") for t in fig.data if getattr(t, "meta", None)]
    assert "wire" not in groups
    assert "picker" not in groups

    col_tr = next(t for t in fig.data if "Cột BTCT" in str(t.name))
    assert col_tr.opacity == 1.0
    box_uids = col_tr.meta["boxUids"]
    assert len(box_uids) * 8 == len(col_tr.x)

    # Kiểm chứng tra O(1) theo chỉ số đỉnh i trên Mesh3d
    picked = find_clicked_3d_element(catalog, {"boxUids": box_uids, "i": 10})
    assert picked is not None and picked["uid"] == box_uids[1]
