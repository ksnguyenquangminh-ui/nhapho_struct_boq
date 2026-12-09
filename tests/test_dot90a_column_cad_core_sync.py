"""Kiểm thử Đợt 90A: Lõi CAD Cột tương tác — Move cột chính, nhận diện cột cấy theo tầng dưới, cảnh báo < Sơ bộ & đồng bộ Tab Sơ bộ toàn nhà."""

from __future__ import annotations

from core.geometry.column_cad_sync import (
    apply_story_column_cad_commit,
    build_confirmed_story_column_rows,
    build_story_column_cad_payload,
    evaluate_column_size_warning,
)
from core.geometry.layout_resolver import resolve_column_placement
from models.project_model import ProjectInfo
from ui.components.p1_overview_helpers import build_overview_column_rows


def test_dot90a_column_cad_move_planted_detection_size_warning_and_roundtrip() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()
    draft = {}

    # 1. Tầng 1: chốt bản vẽ có Move cột chính 1-A (+0.20m X) + 1 cột bổ sung xuống móng (không phải cột cấy)
    pl_t1 = build_story_column_cad_payload(info, 0, "Tầng 1", [], draft, locked=False)
    cols_t1 = pl_t1["columns"]
    c_1a = next(c for c in cols_t1 if c["axis_id"] == "1-A")
    c_1a["move_dx_m"] = 0.20
    c_1a["b_mm"] = 200
    c_1a["h_mm"] = 200  # Nhỏ hơn sơ bộ mặc định 200x300 -> phải cảnh báo < Sơ bộ
    c_1a["orientation_deg"] = 90

    cols_t1.append(
        {
            "id": "CT-1",
            "kind": "custom",
            "active": True,
            "x_grid_m": 2.25,
            "y_grid_m": 4.20,
            "b_mm": 220,
            "h_mm": 300,
            "orientation_deg": 0,
            "edge_align": "center",
        }
    )
    res_t1 = apply_story_column_cad_commit(info, 0, cols_t1, [], draft, lock_after_commit=True)
    assert res_t1["custom_active"] == 1
    assert info.is_column_cad_locked(0) is True

    # Kiểm tra resolve_column_placement đã cộng move_dx_m = +0.20m
    pl_1a = resolve_column_placement(info, "1-A", 200, 200, use_eccentric=True, story_index=0)
    assert abs(pl_1a["dx_m"] - (0.10 + 0.20)) < 1e-3

    # Kiểm tra cảnh báo < Sơ bộ
    warn = evaluate_column_size_warning(200, 200, 200, 300)
    assert warn["is_smaller"] is True
    assert "nhỏ hơn sơ bộ" in warn["message"]

    # 2. Tầng 2: thêm 1 cột ở vị trí (2.25, 10.0) không có cột Tầng 1 đỡ -> tự động nhận diện Cột cấy & đồng bộ planted_columns
    pl_t2 = build_story_column_cad_payload(info, 1, "Tầng 2", [], draft, locked=False)
    assert len(pl_t2["ghost_columns"]) >= 10  # Có bóng mờ tầng 1
    cols_t2 = pl_t2["columns"]
    cols_t2.append(
        {
            "id": "CT-2",
            "kind": "custom",
            "active": True,
            "x_grid_m": 2.25,
            "y_grid_m": 10.0,
            "b_mm": 200,
            "h_mm": 300,
            "orientation_deg": 0,
            "edge_align": "center",
        }
    )
    res_t2 = apply_story_column_cad_commit(info, 1, cols_t2, [], draft, lock_after_commit=True)
    assert res_t2["planted_count"] == 1
    assert any(pc.col_id == "CAD-CC-T2-CT-2" for pc in info.planted_columns)

    # 3. Bảng chốt Tầng 2 & Tab Sơ bộ toàn nhà đều chứa cột cấy CT-2
    rows_t2 = build_confirmed_story_column_rows(info, 1, "Tầng 2", [], draft)
    assert any(r["Ký hiệu"] == "CT-2" and "Cột cấy" in r["Loại cột"] for r in rows_t2)

    ov_rows = build_overview_column_rows(info, [], draft)
    assert any(r["Ký hiệu"] == "CT-1" for r in ov_rows)
    assert any(r["Ký hiệu"] == "CT-2" and "Cột cấy" in r["Đánh giá"] for r in ov_rows)

    # 4. Lưu & nạp lại ProjectInfo bảo toàn custom_columns và column_cad_locked_by_story
    reloaded = ProjectInfo.from_dict(info.to_dict())
    assert reloaded.is_column_cad_locked(0) is True
    assert len(reloaded.stories[0].custom_columns) == 1
    assert reloaded.stories[1].custom_columns[0]["col_id"] == "CT-2"
