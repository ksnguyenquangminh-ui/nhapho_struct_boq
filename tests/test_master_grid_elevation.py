"""Kiểm thử Hệ lưới cao độ mặt đứng chuẩn CAD (phương X & Y, đồng bộ Cổ móng & Cos tầng)."""

from models.project_model import ProjectInfo
from utils.plotting import plot_master_grid_elevation


def test_master_grid_elevation_y_and_x_with_neck():
    info = ProjectInfo()
    info.soil.foundation_neck_height_m = 1.25
    info.ensure_story_layouts(force_reset=True)

    for direction, exp_title in (("Y", "Phương Y"), ("X", "Phương X")):
        fig = plot_master_grid_elevation(info, direction=direction, dark_bg=True)
        assert exp_title in str(fig.layout.title.text)
        assert "13800 mm" in str(fig.layout.title.text)
        assert "Cổ móng 1250 mm" in str(fig.layout.title.text)

        ann_texts = [str(a.text) for a in (fig.layout.annotations or [])]
        joined = "\n".join(ann_texts)
        assert "-1.25" in joined and "Cổ móng" in joined
        assert "±0.00" in joined
        assert "+3.80" in joined
        assert "+7.20" in joined
        assert "+10.60" in joined
        assert "+13.80" in joined

    # Khi Cổ móng = 0 -> không vẽ mức Cổ móng âm
    info.soil.foundation_neck_height_m = 0.0
    fig_no_neck = plot_master_grid_elevation(info, direction="Y", dark_bg=False)
    ann_no_neck = "\n".join(str(a.text) for a in (fig_no_neck.layout.annotations or []))
    assert "Đáy Cổ móng" not in ann_no_neck
    assert "±0.00" in ann_no_neck
