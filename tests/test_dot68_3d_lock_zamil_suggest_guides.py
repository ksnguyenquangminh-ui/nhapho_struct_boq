"""Kiểm thử hồi quy Đợt 68: Khóa 3D Three.js Thép, Gợi ý tiết diện Zamil sạch Sanity Guard, Hướng dẫn 6 bước gộp Miễn trừ & Trích lục TCVN."""

from __future__ import annotations

from pathlib import Path

from core.steel.steel_modal_and_optimizer import check_zamil_sanity_guard
from core.steel.zamil_geometry import suggest_preliminary_zamil_sections
from core.technical_scope import GUIDE_6_STEPS_MD
from models.steel_zamil_model import SteelZamilConfig
from ui.components.steel_3d_threejs import build_steel_threejs_html, build_zamil_3d_payload


def test_dot68_steel_3d_threejs_has_click_to_activate_lock_shield():
    """Trình xem 3D Three.js Kết cấu Thép có lớp phủ khóa click-to-activate, nút Khóa (Esc) và chuyển tiếp cuộn trang."""
    cfg = SteelZamilConfig()
    html = build_steel_threejs_html(build_zamil_3d_payload(cfg), dark_bg=True, height=480)
    assert 'id="steel-3d-shield"' in html
    assert 'id="steel-3d-exit"' in html
    assert "Click chuột trái để xem / xoay 3D" in html
    assert "Khóa 3D (Esc)" in html
    assert "if (!viewerActive3d) return;" in html


def test_dot68_zamil_suggest_preliminary_sections_passes_sanity_guard_zero_errors():
    """Nút Gợi ý tiết diện sơ bộ Khung Zamil không còn tạo vát ngược (ZM-02) hay bản bụng quá mảnh (ZM-05)."""
    for span in (18.0, 24.0, 30.0):
        for crane in (False, True):
            cfg = SteelZamilConfig(span_m=span, eave_height_m=8.0, crane_enabled=crane, crane_capacity_ton=10.0 if crane else 5.0)
            sug = suggest_preliminary_zamil_sections(cfg)
            for k, v in sug.items():
                setattr(cfg, k, v)
            assert cfg.rafter_h_eave_mm >= cfg.rafter_h_mid_mm >= cfg.rafter_h_ridge_mm
            alerts = check_zamil_sanity_guard(cfg)
            codes = {a["code"] for a in alerts}
            assert "ZM-01" not in codes and "ZM-02" not in codes
            assert "ZM-04" not in codes and "ZM-05" not in codes


def test_dot68_unified_6step_guide_merges_disclaimer_and_sidebar_removed_duplicate():
    """Hướng dẫn 6 bước mới đã gộp Phạm vi áp dụng & Miễn trừ; Sidebar đã bỏ 2 mục Miễn trừ rời."""
    assert "PHẠM VI ÁP DỤNG, GIẢ ĐỊNH MÔ HÌNH & MIỄN TRỪ TRÁCH NHIỆM" in GUIDE_6_STEPS_MD
    assert "Shop Drawing CNC" in GUIDE_6_STEPS_MD
    assert "TCVN 5575:2024" in GUIDE_6_STEPS_MD
    assert "TCVN 9386:2012" in GUIDE_6_STEPS_MD

    sb_src = Path("ui/components/sidebar.py").read_text(encoding="utf-8")
    assert 'with st.expander("⚖️ Phạm vi áp dụng' not in sb_src
    assert "📖 Hướng dẫn sử dụng Quy trình 6 bước, Phạm vi áp dụng & Miễn trừ trách nhiệm" in sb_src


def test_dot68_steel_tcvn_guides_include_concrete_standard_excerpts():
    """Cẩm nang thông số TCVN chứa trích lục quy định, công thức và ngưỡng cụ thể thay vì chỉ ghi tên bảng."""
    g_src = Path("ui/components/steel_tcvn_guides.py").read_text(encoding="utf-8")
    assert "Trích lục Quy định TCVN" in g_src
    assert "W_{3s,10} = 0.852" in g_src
    assert "b_o/t_f" in g_src and "3.2\\sqrt{E/f}" in g_src
    assert "e \\ge 1.5" in g_src and "p \\ge 2.5" in g_src
    assert "L_d/180" in g_src
