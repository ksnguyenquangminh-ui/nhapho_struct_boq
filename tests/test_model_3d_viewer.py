"""Kiểm thử Mô hình 3D BIM-lite: đồng bộ Cổ móng (H_cổ), số tầng Tầng 1..N & Cos cao độ tầng."""

from models.project_model import ProjectInfo
from ui.components.model_3d_viewer import plot_building_3d_model
from ui.pages.p1_project_setup import _resize_stories_count


def test_3d_model_syncs_neck_height_story_count_and_level_markers():
    info = ProjectInfo()
    info.soil.foundation_neck_height_m = 1.35
    info.ensure_story_layouts(force_reset=True)

    fig = plot_building_3d_model(info, show_level_markers=True)
    ttl = str(fig.layout.title.text)
    assert "4 tầng" in ttl
    assert f"H={info.total_height_m:.2f}m" in ttl
    assert "Cổ móng=1.35m" in ttl

    # Phải có trace riêng cho Cổ móng nối đúng [-1.35, 0.00]
    nk_tr = next(t for t in fig.data if "Cổ móng" in str(t.name))
    assert abs(min(nk_tr.z) - (-1.35)) < 1e-4
    assert abs(max(nk_tr.z) - 0.0) < 1e-4

    # Phải có trace Cos cao độ & Tên tầng đầy đủ Cổ móng, ±0.00 và đỉnh 4 tầng
    lv_tr = next(t for t in fig.data if str(t.name) == "Cos cao độ & Tên tầng")
    lv_texts = list(lv_tr.text)
    assert any("Cổ móng (-1.35m)" in s for s in lv_texts)
    assert any("Cốt ±0.00" in s for s in lv_texts)
    assert any("+3.80m" in s for s in lv_texts)
    assert any("+7.20m" in s for s in lv_texts)
    assert any("+10.60m" in s for s in lv_texts)
    assert any("+13.80m" in s for s in lv_texts)

    # Đổi sang 2 tầng & Cổ móng = 0.0m -> không còn Cổ móng, chỉ còn 2 tầng (H=7.20m)
    _resize_stories_count(info, 2)
    info.soil.foundation_neck_height_m = 0.0
    info.ensure_story_layouts(force_reset=False)
    fig2 = plot_building_3d_model(info, show_level_markers=True)
    assert "2 tầng" in str(fig2.layout.title.text)
    assert not any("Cổ móng" in str(t.name) for t in fig2.data)
    col_tr = next(t for t in fig2.data if "Cột BTCT" in str(t.name))
    assert abs(max(col_tr.z) - info.total_height_m) < 1e-4
