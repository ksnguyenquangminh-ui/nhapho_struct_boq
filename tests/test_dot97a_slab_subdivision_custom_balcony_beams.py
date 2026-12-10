"""Kiểm thử Đợt 97A: Tự phân nhỏ ô sàn theo dầm đi qua, xóa từng ô con, bỏ công năng ô ghép, vẽ sàn 4 điểm & ban công tùy chỉnh chiều dài + tự sinh Dầm console / Dầm môi."""

from __future__ import annotations

from core.geometry.beam_cad_sync import build_confirmed_story_beam_rows
from core.geometry.slab_cad_sync import (
    BALCONY_BEAM_PREFIX,
    apply_story_slab_cad_commit,
    build_confirmed_story_slab_rows,
    build_story_slab_cad_payload,
    subdivide_bay_by_beams,
)
from core.room_function_catalog import SLAB_UI_ROOM_FUNCTION_LABELS
from models.project_model import ProjectInfo, StoryBeam
from ui.components.p1_overview_helpers import build_overview_beam_rows


def test_dot97a_auto_subdivide_bay_delete_subpanel_and_remove_combined_function() -> None:
    # 1. Không còn 'Cầu thang + WC (ô ghép)' trong danh sách chọn trên Tab Sàn
    assert "Cầu thang + WC (ô ghép)" not in SLAB_UI_ROOM_FUNCTION_LABELS

    info = ProjectInfo()
    info.ensure_story_layouts()
    st0 = info.stories[0]
    xs, ys = info.grid.x_coords_m, info.grid.y_coords_m
    bx0, bx1 = xs[0], xs[1]
    by0, by1 = ys[2], ys[3]  # Ô 0-2
    mx, my = round(0.5 * (bx0 + bx1), 3), round(0.5 * (by0 + by1), 3)

    # Thêm 2 dầm phụ giao chữ thập đi qua giữa ô 0-2 -> phải tự tách thành 4 ô con
    st0.beams.extend(
        [
            StoryBeam(beam_id="DP-H1", label="DP1", beam_type="Dầm phụ", x1_m=bx0, y1_m=my, x2_m=bx1, y2_m=my, b_mm=200, h_mm=300, is_secondary=True, active=True),
            StoryBeam(beam_id="DP-V1", label="DP2", beam_type="Dầm phụ", x1_m=mx, y1_m=by0, x2_m=mx, y2_m=by1, b_mm=200, h_mm=300, is_secondary=True, active=True),
        ]
    )

    draft = {}
    pl = build_story_slab_cad_payload(info, 0, "Sàn Tầng 2", [], draft, locked=False)
    assert "Cầu thang + WC (ô ghép)" not in pl["room_function_labels"]
    sub_02 = [p for p in pl["panels"] if p.get("parent_bay_key") == "0-2"]
    assert len(sub_02) == 4
    assert all(p["func_label"] != "Cầu thang + WC (ô ghép)" for p in sub_02)

    # Xóa 1 ô con (ví dụ ô cầu thang) bằng active=False thay vì vẽ lỗ mở
    panels_ed = list(pl["panels"])
    for p in panels_ed:
        if p["bay_key"] == "0-2_p1":
            p["active"] = False
            p["mode"] = "Trống"

    # Thêm 1 ô sàn vẽ thêm qua 4 điểm
    panels_ed.append(
        {
            "id": "CS-1",
            "kind": "custom_slab",
            "panel_tag": "ST1",
            "active": True,
            "mode": "Sàn chính",
            "func_label": "Phòng ngủ",
            "h_mm": 120,
            "points": [[0.0, 0.0], [2.0, 0.0], [2.0, 1.5], [0.0, 1.5]],
        }
    )

    res = apply_story_slab_cad_commit(info, 0, panels_ed, [], [], draft, lock_after_commit=True)
    assert res["active_panels"] >= 7  # 3 ô lớn + 3 ô con còn lại + 1 sàn 4 điểm

    rows = build_confirmed_story_slab_rows(info, 0, "Sàn Tầng 2", [], draft)
    bay_keys_out = {r["Mã ô"] for r in rows}
    assert "0-2_p1" not in bay_keys_out
    assert {"0-2_p2", "0-2_p3", "0-2_p4"}.issubset(bay_keys_out)
    assert any(r["Mã ô"] == "CS-1" and r["S thực (m²)"] == 3.0 for r in rows)

    # Kiểm tra chữ T (1 dầm ngang + 1 dầm dọc chỉ đi nửa ô) -> tách đúng 3 ô con
    rects_t = subdivide_bay_by_beams(
        0.0, 0.0, 4.0, 4.0,
        [
            {"x1_m": 0.0, "y1_m": 2.0, "x2_m": 4.0, "y2_m": 2.0},
            {"x1_m": 2.0, "y1_m": 0.0, "x2_m": 2.0, "y2_m": 2.0},
        ],
    )
    assert len(rects_t) == 3


def test_dot97a_balcony_partial_length_and_auto_sync_console_edge_beams() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()
    draft = {}

    pl = build_story_slab_cad_payload(info, 0, "Sàn Tầng 2", [], draft, locked=False)
    panels = list(pl["panels"])
    # Bật Ban công trước vươn 1.2m nhưng chỉ chạy dài 2.5m bắt đầu từ 1.0m (không chạy hết 4.5m mặt tiền)
    # Kèm bật cả Dầm console 200x350 & Dầm môi 150x250
    for p in panels:
        if p["bay_key"] == "BC-FRONT":
            p["active"] = True
            p["cantilever_m"] = 1.2
            p["bc_start_m"] = 1.0
            p["bc_length_m"] = 2.5
            p["has_console_beams"] = True
            p["console_b_mm"] = 200
            p["console_h_mm"] = 350
            p["has_edge_beam"] = True
            p["edge_b_mm"] = 150
            p["edge_h_mm"] = 250

    res = apply_story_slab_cad_commit(info, 0, panels, [], [], draft, lock_after_commit=True)
    # 2 dầm console ở 2 đầu (x=1.0 & x=3.5) + 1 dầm môi đầu mút (L=2.5m) = 3 đoạn dầm ban công
    assert res["balcony_beams_count"] == 3

    # Kiểm tra diện tích Ban công chỉ tính theo chiều dài 2.5m (2.5 * 1.2 = 3.0 m2)
    rows_sl = build_confirmed_story_slab_rows(info, 0, "Sàn Tầng 2", [], draft)
    bc_row = next(r for r in rows_sl if r["Mã ô"] == "BC-FRONT")
    assert bc_row["S thực (m²)"] == 3.0
    assert "Dầm console" in bc_row["Đánh giá"] and "Dầm môi" in bc_row["Đánh giá"]

    # Kiểm tra các đoạn dầm BCBM-* tự động xuất hiện ở Tab Dầm & Tab Sơ bộ toàn nhà
    st0_bcbms = [b for b in info.stories[0].beams if b.beam_id.startswith(BALCONY_BEAM_PREFIX)]
    assert len(st0_bcbms) == 3
    bm_rows = build_confirmed_story_beam_rows(info, 0, "Sàn Tầng 2", [], draft)
    assert any(r["Ký hiệu"] == "DM-Tr" and r["Chiều dài L (m)"] == 2.5 for r in bm_rows)
    assert any(r["Ký hiệu"] == "DCX-Tr1" and r["Chiều dài L (m)"] == 1.2 for r in bm_rows)

    info.beam_draw_confirmed["0"] = True
    info.set_beam_cad_locked(0, True)
    ov_bm_rows = build_overview_beam_rows(info, [], draft)
    assert any(r["Ký hiệu"] == "DM-Tr" for r in ov_bm_rows)

    # Lưu / nạp JSON giữ nguyên balcony_configs, slab_subpanel_overrides, custom_slabs
    reloaded = ProjectInfo.from_dict(info.to_dict())
    assert reloaded.stories[0].balcony_configs["BC-FRONT"]["length_m"] == 2.5
    assert reloaded.stories[0].balcony_configs["BC-FRONT"]["has_edge_beam"] is True
