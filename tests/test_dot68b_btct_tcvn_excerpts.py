"""Kiểm thử hồi quy Đợt 68B: Trích lục chi tiết Điều/Bảng/Ngưỡng TCVN trong các Cẩm nang nhánh Nhà Phố BTCT."""

from __future__ import annotations

from pathlib import Path


def test_dot68b_btct_prelim_guides_contain_concrete_tcvn_excerpts():
    """3 bảng Hướng dẫn sơ bộ Cột, Dầm, Sàn (p1_prelim_guides.py) chứa trích lục điều khoản & ngưỡng TCVN cụ thể."""
    src = Path("ui/components/p1_prelim_guides.py").read_text(encoding="utf-8")
    assert "Trích lục Quy định TCVN (Điều / Bảng / Ngưỡng)" in src
    assert "Mục 8.1.2.2.2" in src and "L/600" in src
    assert "Mục 5.4.1.2.2" in src and "Mục 5.4.3.2.1" in src
    assert "Bảng 18" in src and "0.30" in src and "0.40" in src
    assert "Bảng 19" in src and "2L_{cx}" in src


def test_dot68b_btct_materials_and_load_guides_contain_tcvn_excerpts():
    """Hướng dẫn Vật liệu (TCVN 5574:2018) và Tải trọng (TCVN 2737:2023) trích lục rõ hệ số tin cậy & điều khoản."""
    mat_src = Path("ui/components/p1_guides_materials.py").read_text(encoding="utf-8")
    assert "Trích lục Quy định Chính của TCVN 5574:2018" in mat_src
    assert r"\gamma_b = 1.30" in mat_src and r"\gamma_{bt} = 1.50" in mat_src
    assert r"\gamma_s = 1.15" in mat_src and "0.0035" in mat_src

    load_src = Path("ui/components/p2_load_guides_and_wind_viz.py").read_text(encoding="utf-8")
    assert "Trích lục Quy định TCVN 2737:2023 (Bảng 1, Bảng 2 & Mục 6.2)" in load_src
    assert "Trích lục Quy định TCVN 2737:2023 & Cách chọn" in load_src
    assert "Điều 8.2.2" in load_src
