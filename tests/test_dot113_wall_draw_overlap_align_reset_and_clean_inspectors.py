"""Kiểm thử hồi quy Đợt 113:
1. Vẽ tường chống trùng lặp (cảnh báo trực tiếp khi kéo & chặn vẽ chồng kèm tùy chọn ghi đè + Check Model AUD-WALL-OVERLAP).
2. Thoát lệnh vẽ tường (Esc / chuột phải / bấm lại nút Vẽ tường / đổi công cụ) reset sạch wallDrawStart.
3. Chế độ Vẽ tim / Biên trái / Biên phải chuẩn hướng màn hình & không nhảy sang bên khác sau khi click (resolveWallAlignForBeam).
4. Gỡ bỏ khối nhập tay Move/Copy (ΔX, ΔY) khỏi bảng Thuộc tính Cột & Dầm (giữ nguyên lệnh tắt M+Enter / C+Enter).
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_dot113_wall_overlap_warning_screen_align_and_no_flip() -> None:
    laux = (ROOT / "ui/components/struct_cad_editor/frontend/layer_aux_cad.js").read_text(encoding="utf-8")

    for tok in (
        "function detectWallOverlapJS(",
        "function resolveWallAlignForBeam(",
        "TRÙNG TƯỜNG",
        "CẢNH BÁO VẼ TRÙNG LẬP TƯỜNG",
        "btnForceWallOverwrite",
        "btnDismissWallWarn",
        "AUD-WALL-OVERLAP",
    ):
        assert tok in laux, f"Thiếu '{tok}' trong layer_aux_cad.js"

    assert "const rx = dy / L, ry = -dx / L;" in laux
    assert "const wrx = dy / L, wry = -dx / L;" in laux
    assert "resolveWallAlignForBeam(w, cl," in laux


def test_dot113_wall_draw_reset_and_clean_column_beam_inspectors() -> None:
    html = (ROOT / "ui/components/struct_cad_editor/frontend/index.html").read_text(encoding="utf-8")

    assert html.count("state.wallDrawStart = null; state.wallDrawHover = null;") >= 6
    assert "state.beamDrawStart || state.wallDrawStart || state.gridDrawStart" in html
    assert 'state.wallAlignMode = (state.wallAlignMode === "center") ? "edge_left"' in html

    for removed_tok in ("insMoveX", "insMoveY", "btnApplyMove", "btnApplyCopy", "Move / 📋 Copy dầm (mm)"):
        assert removed_tok not in html, f"Còn sót '{removed_tok}' trong index.html"
    for kept_tok in ("btnToolMove", "btnToolCopy", "xfDx", "xfDy", "btnXfApply", "executeTransformDelta"):
        assert kept_tok in html, f"Thiếu công cụ Move/Copy '{kept_tok}' trong index.html"
