"""Kiểm thử hồi quy Đợt 77A: đồng bộ chọn tầng & xác nhận vẽ sàn Bước 1."""

from __future__ import annotations

import pathlib

from models.project_model import ProjectInfo
from ui.components.p1_ground_slab import apply_ground_slab_to_all_stories, get_or_sync_ground_slab
from ui.components.p1_overview_helpers import get_drawn_summary_status


def test_story_toolbar_is_not_isolated_fragment() -> None:
    """render_p1_story_toolbar không được bọc @st.fragment để tránh treo nội dung khi đổi tầng."""
    src = pathlib.Path("ui/components/p1_workspace_panels.py").read_text(encoding="utf-8")
    idx = src.index("def render_p1_story_toolbar")
    preceding = src[max(0, idx - 80):idx]
    assert "@_fragment" not in preceding and "@st.fragment" not in preceding


def test_apply_ground_slab_to_all_stories_marks_all_slabs_drawn() -> None:
    """Áp bố trí & bề dày từ Sàn Tầng 1 lên mọi tầng phải mở khóa đủ N/N tầng ở Tab Sơ bộ."""
    info = ProjectInfo()
    info.slab_draw_confirmed = {}
    gcfg = get_or_sync_ground_slab(info)
    gcfg["default_h_mm"] = 130
    for kb in list(gcfg["bay_thickness_mm"].keys()):
        gcfg["bay_thickness_mm"][kb] = 130
    first_bay = next(iter(gcfg["bay_modes"].keys()))
    gcfg["bay_modes"][first_bay] = "Trống"

    n_applied = apply_ground_slab_to_all_stories(info)
    assert n_applied == len(info.stories)
    assert info.slab_draw_confirmed.get("-1") is True

    stat = get_drawn_summary_status(info)
    assert len(stat["slab_drawn"]) == len(info.stories)
    assert not any("3. Sàn" in m for m in stat["missing_labels"])

    for st_obj in info.stories:
        assert st_obj.bay_modes[first_bay] == "Trống"
        assert all(int(v) == 130 for v in st_obj.bay_thickness_mm.values())


def test_slab_live_preview_enabled_on_table_interaction() -> None:
    """Click sửa ô sàn trên bảng phải kích hoạt live_preview ngay cả khi tầng đã từng xác nhận vẽ."""
    src = pathlib.Path("ui/components/p1_body_subtabs.py").read_text(encoding="utf-8")
    assert '"enabled": bool(_sl_has_inter or ((not _sl_is_conf) and _sl_pv_on))' in src
