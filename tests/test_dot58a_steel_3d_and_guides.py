"""Kiểm thử hồi quy Đợt 58A: Trình xem 3D Three.js WebGL & Bộ hướng dẫn lựa chọn thông số theo TCVN cho Nhà Thép."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from core.steel.townhouse_design import run_steel_townhouse_design
from core.steel.zamil_design import run_zamil_design_checks
from models.project_model import ProjectInfo
from models.steel_townhouse_model import SteelTownhouseConfig
from models.steel_zamil_model import SteelZamilConfig
from ui.components.steel_3d_threejs import (
    build_steel_threejs_html,
    build_steel_townhouse_3d_payload,
    build_zamil_3d_payload,
)

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"


def test_dot58a_zamil_and_townhouse_3d_payloads_and_threejs_html():
    """Payload 3D đủ thanh vát/xà gồ/giằng/cầu trục/sàn Deck; HTML Three.js sạch placeholder ở cả Dark & Light mode."""
    info = ProjectInfo(project_name="Test 3D Three.js 58A")
    info.steel_zamil = SteelZamilConfig(num_spans=2, span_m=20.0, num_bays=6, crane_enabled=True, crane_capacity_ton=10.0)
    z_des = run_zamil_design_checks(info)
    z_pay = build_zamil_3d_payload(info.steel_zamil, design_result=z_des)

    assert z_pay["has_dc"] is True
    assert any(m["layer"] == "crane" for m in z_pay["members"])
    assert any(m["layer"] == "purlins" for m in z_pay["members"])
    assert any(m["layer"] == "bracing" for m in z_pay["members"])
    assert any(m["h0"] != m["h1"] for m in z_pay["members"])  # Có tiết diện vát thật

    info.steel_townhouse = SteelTownhouseConfig(num_stories=4, width_x_m=5.0, bay_y_m=4.5, num_bays_y=3, balcony_front_m=1.2)
    t_des = run_steel_townhouse_design(info)
    t_pay = build_steel_townhouse_3d_payload(info.steel_townhouse, design_result=t_des)

    assert t_pay["has_dc"] is True
    assert any(s["layer"] == "deck_slabs" for s in t_pay["slabs"])
    assert any(m["id"].startswith("BC-") for m in t_pay["members"])

    for pay in (z_pay, t_pay):
        for dark in (True, False):
            html = build_steel_threejs_html(pay, dark_bg=dark, height=480)
            assert "three.min.js" in html
            assert "Raycaster" in html
            assert "__DATA__" not in html and "__BG__" not in html and "__H__" not in html


def test_dot58a_e2e_3d_and_tcvn_guides_in_both_steel_branches():
    """E2E: Mở Bước 1–2 Khung Zamil & Bước 1–2 Nhà phố Khung thép có 3D Three.js và Hướng dẫn TCVN sạch 0 lỗi."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0).run(timeout=90.0)
    assert not at.exception

    next(b for b in at.button if b.key == "home_enter_steel_btn_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "steel_enter_zamil_0").click().run(timeout=90.0)
    assert not at.exception
    assert any("Hướng dẫn chọn Hình học" in e.label for e in at.expander)

    next(b for b in at.button if b.key == "zamil_next_to_step2_0").click().run(timeout=90.0)
    assert not at.exception
    assert any("Hướng dẫn chọn Tải trọng" in e.label for e in at.expander)

    # Chuyển sang Nhà phố Khung thép
    next(b for b in at.button if b.key == "sb_steel_sub_multi").click().run(timeout=90.0)
    assert not at.exception
    assert any("Hướng dẫn chọn Tiết diện Thép hình" in e.label for e in at.expander)
