"""Kiểm thử Đợt 89C: Hình 3 CAD 2D/3D bỏ nút Phối cảnh & Đứng, hiển thị rõ gốc X/Y, lọc nhánh CB & đồng bộ kết cấu 3D."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_dot89c_cad_frontend_removes_iso_front_clarifies_xy_and_renders_cb_struct() -> None:
    html = (ROOT / "ui/components/mep_cad_editor/frontend/index.html").read_text(encoding="utf-8")
    js3d = (ROOT / "ui/components/mep_cad_editor/frontend/cad3d.js").read_text(encoding="utf-8")

    # 1. Đã bỏ nút Phối cảnh và Mặt đứng thừa trên thanh 3D
    assert "btn3dIso" not in html
    assert "btn3dFront" not in html

    # 2. Ghi rõ mốc gốc X, Y đo từ Trục 1 / Trục A & khoảng cách trong phòng
    assert "X từ Trục" in html
    assert "Y từ Trục" in html
    assert "O (0, 0)" in html
    assert "cách tường trái" in html

    # 3. Bộ lọc tách riêng 3 hệ dây theo từng CB + hiển thị phương án ổ cắm trần/sàn
    assert "btnSysLight" in html
    assert "btnSysSock" in html
    assert "btnSysDed" in html
    assert "badgeSockMode" in html
    assert "getActiveBranches" in html

    # 4. 3D dựng đúng cột, dầm, ô sàn thật từ structStory + ống nhánh CB + đường gióng X/Y/Z
    assert "st.structStory" in js3d
    assert "getBranches" in js3d
    assert "addGuideLine" in js3d
    assert "structGroup" in js3d
