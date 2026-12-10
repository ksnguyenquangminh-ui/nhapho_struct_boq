"""Kiểm thử Đợt 94: 3 kiểu định vị cột (Cột biên tự bắt biên trục ngoài / Cột giữa tự bắt giao tim trục / Cột tự do đặt bất kỳ) & khớp bóng mờ Tầng 1 → Tầng 2."""

from __future__ import annotations

from pathlib import Path

from core.geometry.column_cad_sync import (
    COLUMN_PLACEMENT_MODES,
    apply_story_column_cad_commit,
    build_confirmed_story_column_rows,
    build_story_column_cad_payload,
    compute_outer_boundary_snap,
)
from models.project_model import ProjectInfo

ROOT = Path(__file__).resolve().parents[1]


def test_dot94_three_column_placement_modes_and_ghost_exact_alignment() -> None:
    assert COLUMN_PLACEMENT_MODES == ("Cột biên", "Cột giữa", "Cột tự do")
    info = ProjectInfo()
    info.ensure_story_layouts()
    draft = {}
    w_tot = float(info.grid.total_width_m)
    l_tot = float(info.grid.total_length_m)

    # 1. Tự động bắt biên 4 phía & góc
    assert compute_outer_boundary_snap(info, 0.0, 6.2) == (0.0, 6.2, 1, 0)
    assert compute_outer_boundary_snap(info, w_tot, 6.2) == (round(w_tot, 4), 6.2, -1, 0)
    assert compute_outer_boundary_snap(info, 2.0, 0.0) == (2.0, 0.0, 0, 1)
    assert compute_outer_boundary_snap(info, 2.0, l_tot) == (2.0, round(l_tot, 4), 0, -1)
    assert compute_outer_boundary_snap(info, 0.0, 0.0) == (0.0, 0.0, 1, 1)

    # 2. Tầng 1: thêm 3 cột ứng với 3 kiểu: CT-1 (Cột biên trục 1), CT-2 (Cột giữa), CT-3 (Cột tự do)
    pl_t1 = build_story_column_cad_payload(info, 0, "Tầng 1", [], draft, locked=False)
    cols_t1 = list(pl_t1["columns"])
    cols_t1.extend(
        [
            {
                "id": "CT-1", "kind": "custom", "active": True,
                "placement_mode": "Cột biên",
                "x_grid_m": 0.0, "y_grid_m": 6.2,
                "b_mm": 200, "h_mm": 200, "orientation_deg": 0,
            },
            {
                "id": "CT-2", "kind": "custom", "active": True,
                "placement_mode": "Cột giữa",
                "x_grid_m": 0.05, "y_grid_m": 4.25,
                "b_mm": 200, "h_mm": 300, "orientation_deg": 0,
            },
            {
                "id": "CT-3", "kind": "custom", "active": True,
                "placement_mode": "Cột tự do",
                "x_grid_m": 2.15, "y_grid_m": 5.35,
                "b_mm": 200, "h_mm": 300, "orientation_deg": 0,
            },
        ]
    )
    apply_story_column_cad_commit(info, 0, cols_t1, [], draft, lock_after_commit=True)

    # Kiểm tra tọa độ thực sau khi chốt ở Tầng 1
    pl_t1_chk = build_story_column_cad_payload(info, 0, "Tầng 1", [], draft, locked=True)
    ct1 = next(c for c in pl_t1_chk["columns"] if c["id"] == "CT-1")
    ct2 = next(c for c in pl_t1_chk["columns"] if c["id"] == "CT-2")
    ct3 = next(c for c in pl_t1_chk["columns"] if c["id"] == "CT-3")

    assert ct1["placement_mode"] == "Cột biên" and ct1["edge_x"] == 1 and abs(ct1["x_center_m"] - 0.10) < 1e-4
    assert ct2["placement_mode"] == "Cột giữa" and ct2["edge_x"] == 0 and abs(ct2["x_center_m"] - 0.0) < 1e-4 and abs(ct2["y_center_m"] - 4.20) < 1e-4
    assert ct3["placement_mode"] == "Cột tự do" and abs(ct3["x_center_m"] - 2.15) < 1e-4 and abs(ct3["y_center_m"] - 5.35) < 1e-4

    # 3. Lên Tầng 2: bóng mờ của CT-1 phải trùng KHỚP tuyệt đối (x0=0.0, x1=0.20, x_center=0.10)
    pl_t2 = build_story_column_cad_payload(info, 1, "Tầng 2", [], draft, locked=False)
    gh1 = next(g for g in pl_t2["ghost_columns"] if g["id"] == "CT-1")
    assert abs(gh1["x0_m"] - 0.0) < 1e-4
    assert abs(gh1["x1_m"] - 0.20) < 1e-4
    assert abs(gh1["x_center_m"] - 0.10) < 1e-4
    assert abs(gh1["y_center_m"] - 6.20) < 1e-4

    # 4. Bảng chốt hiển thị rõ cột "Kiểu định vị"
    rows = build_confirmed_story_column_rows(info, 0, "Tầng 1", [], draft)
    assert any(r["Ký hiệu"] == "CT-1" and r["Kiểu định vị"] == "Cột biên" for r in rows)
    assert any(r["Ký hiệu"] == "CT-3" and r["Kiểu định vị"] == "Cột tự do" for r in rows)


def test_dot94_ui_replaced_ep_trai_phai_with_three_modes() -> None:
    html = (ROOT / "ui/components/struct_cad_editor/frontend/index.html").read_text(encoding="utf-8")
    col_panel = (ROOT / "ui/components/p1_col_draw_panel.py").read_text(encoding="utf-8")

    # Không còn danh sách Ép Trái / Ép Phải / Ép Sau trong giao diện CAD & bảng Tab Cột
    for old_lbl in ("Ép Trái", "Ép Phải", "Ép Trước", "Ép Sau", "Góc Trái-Trước"):
        assert old_lbl not in html
        assert old_lbl not in col_panel

    # Có đủ 3 kiểu định vị mới
    for new_lbl in ("Cột biên", "Cột giữa", "Cột tự do"):
        assert new_lbl in html
        assert new_lbl in col_panel or "COLUMN_PLACEMENT_MODES" in col_panel
    assert 'id="insColMode"' in html
    assert "✍️ Kiểu định vị" in col_panel
