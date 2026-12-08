"""Kiểm thử hồi quy Đợt 38C — Hiển thị thông minh theo cao độ, bỏ ranh đất, vị trí móng & căn biên Đà kiềng."""

from __future__ import annotations

from pathlib import Path

import pytest

from core.geometry.layout_resolver import (
    resolve_footing_eccentricity_from_column,
    resolve_substructure_beam_placement,
)
from models.project_model import ProjectInfo
from models.substructure_model import get_or_sync_substructure_config, save_substructure_config
from ui.components.foundation_plan_layout import auto_align_foundations_from_columns, ensure_foundation_layout
from ui.components.p1_substructure_tab import (
    get_default_substructure_layer_visibility,
    suggest_substructure_by_stories,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_dot38c_smart_layer_visibility_by_elevation_and_subtab():
    """Chung cao độ hiện cả 3 lớp; khác cao độ tách Móng+GM vs Đà kiềng."""
    # Chung 1 cao độ (H_cổ = 0, không hầm)
    assert get_default_substructure_layer_visibility("fnd", same_elevation=True) == (True, True, True)
    assert get_default_substructure_layer_visibility("tie", same_elevation=True) == (True, True, True)
    assert get_default_substructure_layer_visibility("plinth", same_elevation=True) == (True, True, True)

    # Khác cao độ (H_cổ > 0 hoặc có hầm)
    assert get_default_substructure_layer_visibility("fnd", same_elevation=False) == (True, True, False)
    assert get_default_substructure_layer_visibility("tie", same_elevation=False) == (True, True, False)
    assert get_default_substructure_layer_visibility("plinth", same_elevation=False) == (False, False, True)


def test_dot38c_ui_removes_boundary_and_align_button_and_has_red_green_suggest():
    """Tab 5 bỏ ranh đất, bỏ nút Căn theo cột, đặt tinh chỉnh trên bảng sơ bộ, nút đề xuất có màu đỏ/xanh."""
    sub_src = "\n".join((REPO_ROOT / _fp).read_text(encoding="utf-8") for _fp in ("ui/components/p1_substructure_tab.py", "ui/components/p1_substructure_helpers.py", "ui/components/p1_substructure_fnd_panel.py", "ui/components/p1_substructure_beams_panel.py"))
    assert "show_boundary=False" in sub_src
    assert "sub_fnd_align_col_" not in sub_src
    assert "sub_btn_confirm_fnd_item_" in sub_src
    assert "sub_fi_pos_" in sub_src
    assert "Vị trí ĐK" in sub_src
    # Đảm bảo khối xác nhận tinh chỉnh móng đứng TRƯỚC khối render bảng sơ bộ
    assert sub_src.index("sub_btn_confirm_fnd_item_") < sub_src.index("if is_prelim_suggested:")

    geo_src = (REPO_ROOT / "ui/components/p1_geotech_foundation.py").read_text(encoding="utf-8")
    assert "ng-btn-green" in geo_src and "ng-btn-red" in geo_src
    assert "is_prelim_suggested=_is_prelim_suggested" in geo_src


def test_dot38c_footing_position_override_corner_edge_inner():
    """Override Móng góc / Móng biên / Móng giữa tính đúng tọa độ mép & lệch tâm."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    axis_id = f"{info.grid.x_labels[0]}-{info.grid.y_labels[0]}"

    # Móng giữa -> đồng tâm (ex = ey = 0)
    r_in = resolve_footing_eccentricity_from_column(info, axis_id, 1.4, 1.4, 200, 300, position_override="inner")
    assert r_in["ecc_x_m"] == pytest.approx(0.0, abs=1e-4)
    assert r_in["ecc_y_m"] == pytest.approx(0.0, abs=1e-4)

    # Móng góc (ép biên trái X+ và trước Y+) -> x0 == 0 và y0 == 0
    r_cn = resolve_footing_eccentricity_from_column(
        info, axis_id, 1.4, 1.4, 200, 300, position_override="corner", edge_x_override=1, edge_y_override=1
    )
    assert r_cn["x0_m"] == pytest.approx(0.0, abs=1e-3)
    assert r_cn["y0_m"] == pytest.approx(0.0, abs=1e-3)

    # Móng biên 1 cạnh (chỉ ép biên trái X+, phương Y đồng tâm)
    r_ed = resolve_footing_eccentricity_from_column(
        info, axis_id, 1.4, 1.4, 200, 300, position_override="edge", edge_x_override=1, edge_y_override=None
    )
    assert r_ed["x0_m"] == pytest.approx(0.0, abs=1e-3)
    assert r_ed["ecc_y_m"] == pytest.approx(0.0, abs=1e-4)

    # auto_align_foundations_from_columns phải tôn trọng position_override
    lay = ensure_foundation_layout(info)
    it0 = next(it for it in lay["items"] if it["axis"] == axis_id)
    it0["position_override"] = "inner"
    auto_align_foundations_from_columns(info, lay, force_non_concentric=False)
    assert it0["ecc_x_m"] == pytest.approx(0.0, abs=1e-4)
    assert it0["ecc_y_m"] == pytest.approx(0.0, abs=1e-4)


def test_dot38c_plinth_beam_edge_vs_inner_alignment():
    """Đà kiềng biên ép mép phẳng trục lưới (±b/2), Đà kiềng giữa đồng tâm (offset = 0)."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    cfg = get_or_sync_substructure_config(info)
    assert cfg.plinth_beams

    pb = cfg.plinth_beams[0]
    pb.b_mm = 200

    # Ép là Đà kiềng biên -> độ lệch = ±0.10 m theo phương vuông góc trục
    pb.position_mode = "edge"
    res_edge = save_substructure_config(info, cfg)
    pb_edge = next(p for p in res_edge.active_plinth_beams if p.segment_id == pb.segment_id)
    off_edge = abs(pb_edge.dy_off_m) if pb.axis_dir == "X" else abs(pb_edge.dx_off_m)
    assert off_edge == pytest.approx(0.10, abs=1e-4)

    # Ép là Đà kiềng giữa -> đồng tâm (dx_off = dy_off = 0)
    pb.position_mode = "inner"
    res_in = save_substructure_config(info, cfg)
    pb_in = next(p for p in res_in.active_plinth_beams if p.segment_id == pb.segment_id)
    assert pb_in.dx_off_m == pytest.approx(0.0, abs=1e-4)
    assert pb_in.dy_off_m == pytest.approx(0.0, abs=1e-4)

    # Biên đảo chiều -> ngược dấu với edge
    pl_e = resolve_substructure_beam_placement(info, "X", "1-A", "2-A", 0.0, 0.0, 4.0, 0.0, 200, position_mode="edge")
    pl_f = resolve_substructure_beam_placement(info, "X", "1-A", "2-A", 0.0, 0.0, 4.0, 0.0, 200, position_mode="edge_flip")
    assert pl_e["dy_off_m"] == pytest.approx(-pl_f["dy_off_m"], abs=1e-4)


def test_dot38c_suggest_marks_prelim_suggested_flag():
    """Chưa gọi suggest -> prelim_suggested=False; gọi suggest -> prelim_suggested=True."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    lay = ensure_foundation_layout(info)
    assert not bool(lay.get("prelim_suggested", False))

    suggest_substructure_by_stories(info)
    assert info.soil.foundation_layout.get("prelim_suggested") is True
    assert info.soil.foundation_layout.get("prelim_suggested_ftype") == info.soil.foundation_type
