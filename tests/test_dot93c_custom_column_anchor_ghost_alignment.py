"""Kiểm thử Đợt 93C: Cột vẽ thêm ép biên tiếng Việt ở Tầng 1 khớp tuyệt đối bóng mờ tầng dưới ở Tầng 2."""

from __future__ import annotations

from core.geometry.column_cad_sync import (
    _resolve_anchor_edge,
    apply_story_column_cad_commit,
    build_story_column_cad_payload,
)
from models.project_model import ProjectInfo


def test_dot93c_custom_column_vietnamese_anchor_matches_upper_story_ghost_exact() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()
    draft = {}

    # 1. Tầng 1: vẽ thêm cột CT-1 (200x200) tại trục 1 (x=0.0, y=6.2), chọn điểm bám "Ép Trái"
    pl_t1 = build_story_column_cad_payload(info, 0, "Tầng 1", [], draft, locked=False)
    cols_t1 = list(pl_t1["columns"])
    cols_t1.append(
        {
            "id": "CT-1",
            "kind": "custom",
            "active": True,
            "x_grid_m": 0.0,
            "y_grid_m": 6.2,
            "b_mm": 200,
            "h_mm": 200,
            "orientation_deg": 0,
            "edge_align": "Ép Trái",
        }
    )
    apply_story_column_cad_commit(info, 0, cols_t1, [], draft, lock_after_commit=True)

    # Kiểm tra tọa độ tâm & biên của CT-1 ở Tầng 1 phải dịch +0.10m theo X (mép trái nằm đúng trục 1 x=0.0)
    pl_t1_after = build_story_column_cad_payload(info, 0, "Tầng 1", [], draft, locked=True)
    ct1 = next(c for c in pl_t1_after["columns"] if c["id"] == "CT-1")
    assert ct1["edge_x"] == 1 and ct1["edge_y"] == 0
    assert abs(ct1["x_center_m"] - 0.10) < 1e-4
    assert abs(ct1["y_center_m"] - 6.20) < 1e-4

    # 2. Lên Tầng 2: bóng mờ tầng dưới của CT-1 phải trùng KHỚP 100% vị trí (x0=0.0, x1=0.2, x_center=0.10)
    pl_t2 = build_story_column_cad_payload(info, 1, "Tầng 2", [], draft, locked=False)
    ghost_ct1 = next(g for g in pl_t2["ghost_columns"] if g["id"] == "CT-1")
    assert abs(ghost_ct1["x0_m"] - 0.0) < 1e-4
    assert abs(ghost_ct1["x1_m"] - 0.20) < 1e-4
    assert abs(ghost_ct1["x_center_m"] - 0.10) < 1e-4
    assert abs(ghost_ct1["y_center_m"] - 6.20) < 1e-4

    # 3. Đặt cột CT-2 ở Tầng 2 cùng vị trí & cùng "Ép Trái" -> phải nhận diện Cột liên tục (KHÔNG bị báo Cột cấy)
    cols_t2 = list(pl_t2["columns"])
    cols_t2.append(
        {
            "id": "CT-2",
            "kind": "custom",
            "active": True,
            "x_grid_m": 0.0,
            "y_grid_m": 6.2,
            "b_mm": 200,
            "h_mm": 200,
            "orientation_deg": 0,
            "edge_align": "Ép Trái",
        }
    )
    res_t2 = apply_story_column_cad_commit(info, 1, cols_t2, [], draft, lock_after_commit=True)
    assert res_t2["planted_count"] == 0

    # 4. Đủ 9 nhãn tiếng Việt đều giải mã chính xác
    expected = {
        "Đồng tâm": (0, 0),
        "Ép Trái": (1, 0),
        "Ép Phải": (-1, 0),
        "Ép Trước": (0, 1),
        "Ép Sau": (0, -1),
        "Góc Trái-Trước": (1, 1),
        "Góc Phải-Trước": (-1, 1),
        "Góc Trái-Sau": (1, -1),
        "Góc Phải-Sau": (-1, -1),
    }
    for lbl, pair in expected.items():
        assert _resolve_anchor_edge(lbl) == pair
