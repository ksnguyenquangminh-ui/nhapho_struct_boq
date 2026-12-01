"""tests/test_p2_load_transfer_ui_upgrade.py
Kiểm thử hồi quy 4 nâng cấp Tab 4 (Sơ đồ Truyền tải — Bước 2):
1. Gỡ Sơ đồ Sankey khỏi giao diện ui/pages/p2_loads.py (giữ nguyên hàm trong plotting.py).
2. Nâng cấp Mặt bằng truyền tải 2D + bổ sung Mặt đứng truyền tải 2D (Khung X / Khung Y).
3. Bổ sung thuyết minh hướng dẫn chọn & ý nghĩa 2 trạng thái ULS và SLS.
4. Bổ sung 2 sơ đồ minh họa kỹ thuật trong phần Thuyết minh chi tiết quy trình truyền tải.
"""

from pathlib import Path

from core.analysis.load_transfer import build_full_load_transfer_report
from core.loads.dead_live_load import get_default_finishing_layers
from models.project_model import ProjectInfo
from utils.plotting import (
    plot_load_transfer_elevation,
    plot_load_transfer_plan,
    plot_load_transfer_sankey,
    plot_load_transfer_theory_diagrams,
)


def test_p2_loads_ui_removed_sankey_and_added_guides_and_elevation():
    txt = (
        Path("ui/pages/p2_loads.py").read_text(encoding="utf-8")
        + "\n"
        + Path("ui/components/p2_transfer_wind_tabs.py").read_text(encoding="utf-8")
    )
    assert "plot_load_transfer_sankey(" not in txt
    assert "plot_load_transfer_elevation(" in txt
    assert "plot_load_transfer_theory_diagrams(" in txt
    assert "📖 ULS / SLS" in txt
    assert "Mặt đứng truyền tải" in txt


def test_load_transfer_plan_elevation_and_theory_diagrams():
    info = ProjectInfo()
    info.soil.foundation_neck_height_m = 1.0
    info.ensure_story_layouts()
    layers = get_default_finishing_layers()
    rep = build_full_load_transfer_report(info, finishing_layers=layers)

    # Tương thích ngược hàm Sankey
    assert plot_load_transfer_sankey(rep) is not None

    # Mặt bằng truyền tải 2D (cả 2 chế độ & 2 nền)
    for vm in ("slab_to_beam", "tributary_to_col"):
        for dark in (True, False):
            fig_p = plot_load_transfer_plan(info, rep, story_index=0, view_mode=vm, load_state="design", dark_bg=dark)
            if vm == "slab_to_beam":
                assert len(fig_p.data) >= 5
            else:
                assert len(fig_p.data) >= 2 and len(fig_p.layout.shapes) >= 4
            assert len(str(fig_p.layout.title.text)) < 75  # Tiêu đề gọn không đè modebar

    # Mặt đứng truyền tải 2D (Khung X & Khung Y, ULS & SLS)
    for d in ("X", "Y"):
        for st_mode in ("design", "standard"):
            fig_e = plot_load_transfer_elevation(info, rep, direction=d, axis_index=0, load_state=st_mode, dark_bg=True)
            assert len(fig_e.data) >= 5
            assert len(fig_e.layout.annotations) >= 6

    # 2 Sơ đồ minh họa trong Thuyết minh quy trình truyền tải
    fig_t1, fig_t2 = plot_load_transfer_theory_diagrams(dark_bg=True)
    assert len(fig_t1.layout.annotations) >= 6
    assert len(fig_t2.layout.annotations) >= 10
