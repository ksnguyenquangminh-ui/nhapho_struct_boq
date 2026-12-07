"""Kiểm thử hồi quy Đợt 62: Liên kết Component Method (Prying, Panel Zone, Concrete Breakout) & BOQ Sơn PCCC (Ap/V)."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from core.steel.steel_connections_fire_boq import (
    calc_section_fire_surface_params,
    check_anchor_concrete_breakout,
    check_endplate_prying_and_bearing,
    check_panel_zone_shear,
)
from core.steel.townhouse_connections_boq import build_steel_townhouse_connections_and_boq
from core.steel.zamil_connections_boq import build_zamil_connections_and_boq
from core.steel.zamil_geometry import calc_i_section_props
from models.project_model import ProjectInfo

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"


def test_dot62_component_method_prying_panel_zone_and_breakout_physics():
    """Kiểm chứng cơ học Prying 3 chế độ, Panel Zone tăng cường bản ốp t_dp, và hình nón bê tông."""
    pr_thin = check_endplate_prying_and_bearing(70.0, 25.0, 20, 10, 310.0, 400.0, 245.0, 260)
    pr_thick = check_endplate_prying_and_bearing(70.0, 25.0, 20, 28, 310.0, 400.0, 245.0, 260)
    assert pr_thin["F_T_Rd_kN"] < pr_thick["F_T_Rd_kN"]
    assert pr_thin["eta_tstub"] > pr_thick["eta_tstub"]

    pz_fail = check_panel_zone_shear(450.0, 500.0, 14.0, 40.0, 400.0, 6.0, 200.0, 12.0, 180.0, 310.0)
    assert pz_fail["eta_panel_zone"] > 1.0 and pz_fail["doubler_plate_t_mm"] >= 6
    assert pz_fail["eta_after_doubler"] <= 1.0
    pz_ok = check_panel_zone_shear(120.0, 500.0, 14.0, 30.0, 500.0, 12.0, 250.0, 16.0, 180.0, 310.0)
    assert pz_ok["ok"] is True and pz_ok["doubler_plate_t_mm"] == 0

    cb_shallow = check_anchor_concrete_breakout(120.0, 4, 400, 600, 400, fck_MPa=20.0)
    cb_deep = check_anchor_concrete_breakout(120.0, 4, 800, 600, 400, fck_MPa=20.0)
    assert cb_deep["N_Rd_c_kN"] > cb_shallow["N_Rd_c_kN"]

    sec = calc_i_section_props("I300", 300.0, 150.0, 6.5, 9.0)
    p4 = calc_section_fire_surface_params(sec, exposed_sides=4)
    p3 = calc_section_fire_surface_params(sec, exposed_sides=3)
    assert p4["Hp_m"] > p3["Hp_m"] and p4["Ap_V"] > p3["Ap_V"] > 100.0


def test_dot62_zamil_and_townhouse_connections_fire_boq_and_e2e_step5():
    """Cả Zamil & Nhà phố Thép trả về đủ Component Method, diện tích sơn chống gỉ/chống cháy (Ap/V) và chạy sạch Bước 5."""
    info = ProjectInfo(project_name="Test 62 Component & Fire", wind_zone="II", terrain_category="B")

    z_cb = build_zamil_connections_and_boq(info)
    assert "concrete_breakout" in z_cb["base_conn"]
    assert "prying" in z_cb["eave_conn"] and "panel_zone" in z_cb["eave_conn"]
    assert z_cb["kpi"]["rust_paint_m2"] > 50.0 and z_cb["kpi"]["fire_paint_m2"] > 50.0
    assert z_cb["kpi"]["max_Ap_V"] > 50.0
    assert any(r["Hạng mục"] == "Sơn chống cháy" for r in z_cb["boq_rows"])

    t_cb = build_steel_townhouse_connections_and_boq(info)
    assert "concrete_breakout" in t_cb["base_conn"]
    assert "prying" in t_cb["beam_col_conn"] and "panel_zone" in t_cb["beam_col_conn"]
    assert t_cb["kpi"]["rust_paint_m2"] > t_cb["kpi"]["fire_paint_m2"] > 30.0
    assert any(r["Hạng mục"] == "Sơn chống cháy" for r in t_cb["boq_rows"])

    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0).run(timeout=90.0)
    assert not at.exception
    next(b for b in at.button if b.key == "home_enter_steel_btn_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "steel_enter_zamil_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "zamil_top_step_4_0").click().run(timeout=90.0)
    assert not at.exception
    assert any("Component Method" in e.label for e in at.expander)
    assert any("Sơn chống cháy PCCC" in e.label for e in at.expander)

    next(b for b in at.button if b.key == "sb_steel_sub_multi").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "multi_top_step_4_0").click().run(timeout=90.0)
    assert not at.exception
    assert any("Component Method" in e.label for e in at.expander)
