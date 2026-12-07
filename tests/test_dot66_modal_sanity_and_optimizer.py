"""Kiểm thử hồi quy Đợt 66: Phân tích Dao động riêng (Modal Analysis), Sanity Guard Bước 1 & Tối ưu Tiết diện 1 chạm Bước 4."""

from __future__ import annotations

import ast
import math
from pathlib import Path

import numpy as np
from streamlit.testing.v1 import AppTest

from core.steel.steel_modal_and_optimizer import (
    check_townhouse_sanity_guard,
    check_zamil_sanity_guard,
    optimize_townhouse_sections,
    optimize_zamil_sections,
    run_townhouse_modal_analysis,
    solve_shear_modal_eigen,
)
from core.steel.townhouse_design import run_steel_townhouse_design
from core.steel.zamil_design import run_zamil_design_checks
from models.project_model import ProjectInfo
from models.steel_townhouse_model import SteelTownhouseConfig
from models.steel_zamil_model import SteelZamilConfig

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"


def test_dot66_modal_eigen_exact_2dof_and_4story_townhouse_physics():
    """Kiểm chứng giải tích 2-DOF chính xác (< 0.01%) và quy luật vật lý dao động riêng 4 tầng (T1>T2>T3, cột lớn -> T1 giảm)."""
    k, m = 40000.0, 20.0
    K2 = np.array([[2.0 * k, -k], [-k, k]], dtype=float)
    M2 = np.array([m, m], dtype=float)
    res2 = solve_shear_modal_eigen(K2, M2)

    w1_exact = ((math.sqrt(5.0) - 1.0) / 2.0) * math.sqrt(k / m)
    w2_exact = ((math.sqrt(5.0) + 1.0) / 2.0) * math.sqrt(k / m)
    T1_exact = 2.0 * math.pi / w1_exact
    T2_exact = 2.0 * math.pi / w2_exact
    assert abs(res2["modes"][0]["period_s"] - T1_exact) / T1_exact < 0.001
    assert abs(res2["modes"][1]["period_s"] - T2_exact) / T2_exact < 0.001
    assert abs(res2["modes"][-1]["cum_mass_pct"] - 100.0) < 0.05

    # Khung nhà phố thép 4 tầng: tăng độ cứng cột H200 -> H300 phải làm giảm chu kỳ cơ bản T1
    info_soft = ProjectInfo(project_name="Modal Soft", wind_zone="II", terrain_category="C")
    info_soft.steel_townhouse = SteelTownhouseConfig(col_profile="H200x200x8x12")
    info_stiff = ProjectInfo(project_name="Modal Stiff", wind_zone="II", terrain_category="C")
    info_stiff.steel_townhouse = SteelTownhouseConfig(col_profile="H300x300x10x15")

    m_soft = run_townhouse_modal_analysis(info_soft)
    m_stiff = run_townhouse_modal_analysis(info_stiff)
    assert m_soft["T1_X_s"] > m_stiff["T1_X_s"] > 0.05
    assert m_soft["T1_Y_s"] > m_stiff["T1_Y_s"] > 0.05
    assert m_soft["X"]["modes"][0]["period_s"] > m_soft["X"]["modes"][1]["period_s"] > m_soft["X"]["modes"][2]["period_s"]
    assert abs(m_soft["X"]["modes"][-1]["cum_mass_pct"] - 100.0) < 0.1


def test_dot66_sanity_guard_and_one_click_optimizers():
    """Sanity Guard bắt đúng lỗi cấu tạo & Bộ tối ưu 1 chạm tự cứu khung thiếu bền về ĐẠT."""
    # 1. Sanity Guard Zamil phát hiện vát ngược & độ dốc nhỏ
    bad_z = SteelZamilConfig(col_h_bot_mm=700, col_h_top_mm=400, roof_slope_pct=5.0)
    z_alerts = check_zamil_sanity_guard(bad_z)
    assert any(a["severity"] == "error" and a["code"] == "ZM-01" for a in z_alerts)
    assert any(a["code"] == "ZM-08" for a in z_alerts)

    # 2. Sanity Guard Nhà phố Thép phát hiện chân Khớp ở nhà nhiều tầng
    bad_t = SteelTownhouseConfig(base_support="Khớp", main_beam_profile="I200x100x5.5x8")
    t_alerts = check_townhouse_sanity_guard(bad_t)
    assert any(a["code"] == "TH-04" for a in t_alerts)

    # 3. Auto-Optimizer Zamil cứu khung quá mảnh (h_nách=350, tw=5, tf=6) về ĐẠT 100%
    info_z = ProjectInfo(project_name="Opt Zamil", wind_zone="II", terrain_category="B")
    info_z.steel_zamil = SteelZamilConfig(
        span_m=24.0, eave_height_m=8.0, col_h_bot_mm=250, col_h_top_mm=350, col_bf_mm=150, col_tw_mm=5, col_tf_mm=6,
        rafter_h_eave_mm=350, rafter_h_mid_mm=250, rafter_h_ridge_mm=250, rafter_bf_mm=150, rafter_tw_mm=5, rafter_tf_mm=6,
    )
    opt_z = optimize_zamil_sections(info_z)
    assert opt_z["cur_ok"] is False and opt_z["found_passing"] is True
    for k, v in opt_z["opt_params"].items():
        setattr(info_z.steel_zamil, k, v)
    des_after_z = run_zamil_design_checks(info_z)
    assert des_after_z["overall_ok"] is True

    # 4. Auto-Optimizer Nhà phố Thép cứu khung cột/dầm nhỏ về ĐẠT
    info_t = ProjectInfo(project_name="Opt Townhouse", wind_zone="II", terrain_category="C")
    info_t.steel_townhouse = SteelTownhouseConfig(col_profile="H200x200x8x12", main_beam_profile="I200x100x5.5x8", tie_beam_profile="I200x100x5.5x8")
    opt_t = optimize_townhouse_sections(info_t)
    assert opt_t["found_passing"] is True
    for k, v in opt_t["opt_params"].items():
        setattr(info_t.steel_townhouse, k, v)
    des_after_t = run_steel_townhouse_design(info_t)
    assert all(r["ok"] for r in des_after_t["column_checks"])
    assert all(r["ok"] for r in des_after_t["beam_checks"])


def test_dot66_e2e_sanity_guard_modal_and_optimizer_ui_and_help():
    """E2E: Bước 1 có Sanity Guard, Bước 3 Nhà phố Thép có Modal Analysis, Bước 4 cả 2 nhánh có Tối ưu 1 chạm & đủ help=."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0).run(timeout=90.0)
    assert not at.exception

    next(b for b in at.button if b.key == "home_enter_steel_btn_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "steel_enter_zamil_0").click().run(timeout=90.0)
    assert any("Sanity Guard" in e.label for e in at.expander)

    next(b for b in at.button if b.key == "zamil_top_step_3_0").click().run(timeout=90.0)
    assert not at.exception
    assert any("Tối ưu 1 chạm" in e.label for e in at.expander)

    next(b for b in at.button if b.key == "sb_steel_sub_multi").click().run(timeout=90.0)
    assert any("Sanity Guard" in e.label for e in at.expander)

    next(b for b in at.button if b.key == "multi_top_step_2_0").click().run(timeout=90.0)
    assert not at.exception
    assert any("Chu kỳ Mode 1–3" in e.label for e in at.expander)

    next(b for b in at.button if b.key == "multi_top_step_3_0").click().run(timeout=90.0)
    assert not at.exception
    assert any("Tối ưu 1 chạm" in e.label for e in at.expander)

    widget_names = {"button", "download_button", "selectbox", "radio", "number_input", "text_input", "checkbox"}
    for rel in ("ui/pages/p_steel_design.py", "ui/components/steel_zamil_step3_4.py", "ui/components/steel_townhouse_step3_4.py"):
        tree = ast.parse(Path(rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in widget_names:
                kw_names = {kw.arg for kw in node.keywords}
                assert "help" in kw_names, f"{rel}:L{node.lineno} thiếu help="
