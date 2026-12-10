"""Kiểm thử Đợt 93B: Lớp khóa khung nhìn, OSNAP chuẩn AutoCAD, Move/Copy 2 điểm, cảm ứng điện thoại & trạng thái not_drawn."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_dot93b_viewport_lock_osnap_copy_move_touch_and_not_drawn_state() -> None:
    html = (ROOT / "ui/components/struct_cad_editor/frontend/index.html").read_text(encoding="utf-8")
    col_panel = (ROOT / "ui/components/p1_col_draw_panel.py").read_text(encoding="utf-8")
    bm_panel = (ROOT / "ui/components/p1_beam_draw_panel.py").read_text(encoding="utf-8")
    sl_panel = (ROOT / "ui/components/p1_slab_draw_panel.py").read_text(encoding="utf-8")

    # 1. Lớp khóa khung nhìn (click/chạm mới mở khóa tương tác)
    assert 'id="viewportShield"' in html
    assert "viewportUnlocked: false" in html
    assert "setViewportUnlocked" in html

    # 2. Tùy chọn OSNAP chuẩn AutoCAD + F8 Vuông góc
    assert "./cad_osnap_tools.js" in html
    for tok in ("chkOsnapInt", "chkOsnapEnd", "chkOsnapMid", "chkOsnapCen", "chkOsnapPer", "chkOsnapGrid", "btnOrtho"):
        assert tok in html

    # 3. Thao tác Move / Copy 2 điểm chuẩn AutoCAD + thanh nhập nhanh ΔX/ΔY + nút đưa cột về đúng nút trục
    for tok in ("btnToolMove", "btnToolCopy", "btnToolPan", "executeTransformDelta", "btnApplyCopy", "btnSnapBackGrid"):
        assert tok in html

    # 4. Mở rộng cảm ứng điện thoại (Pinch-to-zoom, cụm nút Zoom, ngăn kéo Inspector)
    for tok in ("bindTouchHandlers", "touch-cluster", "btnToggleIns", "mobile-open"):
        assert tok in html

    # 5. Phân biệt rõ trạng thái not_drawn (chưa bấm Xác nhận vẽ) với locked trên cả 3 tab
    assert "state.notDrawn" in html
    assert '"not_drawn"' in col_panel
    assert '"not_drawn"' in bm_panel
    assert '"not_drawn"' in sl_panel
