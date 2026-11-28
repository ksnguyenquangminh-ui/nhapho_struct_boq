"""Kiểm thử chuẩn hóa Tầng Mái tách riêng (Tầng 1 ±0.00 -> Tầng 2..N -> Tầng Mái) & tính thép sàn mái."""

from models.project_model import ProjectInfo, get_story_slab_level_name
from ui.components.model_3d_viewer import plot_building_3d_model
from ui.pages.p4_rebar_design import _autogenerate_slabs_with_keys
from utils.plotting import plot_master_grid_elevation


def test_4_story_slab_levels_include_explicit_tang_mai():
    info = ProjectInfo()
    info.ensure_story_layouts(force_reset=True)

    lvl_names = [get_story_slab_level_name(info.stories, i) for i in range(len(info.stories))]
    assert lvl_names == ["Tầng 2", "Tầng 3", "Tầng 4", "Tầng Mái"]

    # Bước 4 tự sinh ô sàn cho Tầng 2, Tầng 3, Tầng 4 và Tầng Mái
    slabs, _ = _autogenerate_slabs_with_keys(info)
    slab_stories = list(dict.fromkeys(p.story_name for p in slabs))
    assert "Tầng Mái" in slab_stories
    assert slab_stories == ["Tầng 2", "Tầng 3", "Tầng 4", "Tầng Mái"]

    roof_slabs = [p for p in slabs if p.story_name == "Tầng Mái"]
    assert len(roof_slabs) > 0
    assert all(p.usage == "I1_SAN_THUONG" for p in roof_slabs)

    # 3D BIM-lite & Lưới cao độ mặt đứng hiển thị sạch "Tầng Mái" (không có "Mái (Tầng 4)")
    fig_3d = plot_building_3d_model(info, show_level_markers=True)
    lv_tr = next(t for t in fig_3d.data if str(t.name) == "Cos cao độ & Tên tầng")
    lv_txts = list(lv_tr.text)
    assert any("Tầng Mái (+13.80m)" in s for s in lv_txts)
    assert not any("Mái (Tầng 4)" in s for s in lv_txts)

    fig_el = plot_master_grid_elevation(info, direction="Y", dark_bg=True)
    ann_txt = "\n".join(str(a.text) for a in (fig_el.layout.annotations or []))
    assert "Tầng Mái" in ann_txt
    assert "Mái (Tầng 4)" not in ann_txt
