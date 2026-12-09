"""Kiểm thử Đợt 90B: Khung CAD Kết cấu Tương tác dùng chung (struct_cad_editor) + Layer Cột."""

from __future__ import annotations

from pathlib import Path

from ui.components.struct_cad_editor import render_struct_column_cad_editor

ROOT = Path(__file__).resolve().parents[1]


def test_dot90b_struct_cad_editor_assets_and_column_layer_features() -> None:
    assert callable(render_struct_column_cad_editor)
    html = (ROOT / "ui/components/struct_cad_editor/frontend/index.html").read_text(encoding="utf-8")
    js = (ROOT / "ui/components/struct_cad_editor/frontend/layer_columns.js").read_text(encoding="utf-8")

    # 1. Nút xoay Ngang/Dọc (mặc định cạnh dài nằm ngang), bắt điểm, bóng mờ, Dim, Undo/Redo
    assert "btnOrientH" in html
    assert "btnOrientV" in html
    assert "btnSnap" in html
    assert "btnGhost" in html
    assert "btnDims" in html
    assert "btnUndo" in html
    assert "state.landscape = (state.lengthM >= state.widthM)" in html

    # 2. Thao tác đầy đủ trên cột chính & cột thêm: đổi b/h, xoay, Move, xóa, Chốt/Sửa
    assert "btnToolAdd" in html
    assert "insMoveX" in html
    assert "insMoveY" in html
    assert "btnCommitLock" in html
    assert "btnUnlockEdit" in html
    assert "commit_lock" in html
    assert "unlock_edit" in html

    # 3. Layer cột: cảnh báo < Sơ bộ & Cột cấy + Auto-Dim
    assert "evalSizeWarn" in js
    assert "checkPlanted" in js
    assert "⚠ CỘT CẤY" in js
    assert "⚠ < SB" in js
