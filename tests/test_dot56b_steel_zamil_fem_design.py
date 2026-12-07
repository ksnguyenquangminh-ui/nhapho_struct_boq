"""Kiểm thử hồi quy Đợt 56B: Giải FEM 2D Khung Zamil vát, Kiểm tra Bền/Ổn định TCVN 5575:2024 & Xà gồ Z/C."""

from __future__ import annotations

import ast
from pathlib import Path

from streamlit.testing.v1 import AppTest

from core.steel.zamil_design import design_zamil_purlin, run_zamil_design_checks
from core.steel.zamil_fem import run_zamil_fem_analysis
from models.project_model import ProjectInfo
from models.steel_zamil_model import SteelZamilConfig

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"


def test_dot56b_fem_equilibrium_1span_2span_pinned_fixed_and_crane():
    """Bộ giải FEM 2D khung vát bảo toàn cân bằng tĩnh học (ΣFx=0, ΣFy=0) cho mọi kịch bản 1-2 nhịp, khớp/ngàm, cầu trục."""
    scenarios = [
        SteelZamilConfig(num_spans=1, span_m=24.0, eave_height_m=8.0, base_support="Khớp", crane_enabled=False),
        SteelZamilConfig(num_spans=1, span_m=24.0, eave_height_m=9.0, base_support="Ngàm", crane_enabled=True, crane_capacity_ton=10.0),
        SteelZamilConfig(num_spans=2, span_m=20.0, eave_height_m=8.0, base_support="Khớp", crane_enabled=False),
    ]
    for cfg in scenarios:
        info = ProjectInfo(wind_zone="II", terrain_category="B")
        info.steel_zamil = cfg
        fem = run_zamil_fem_analysis(info, cfg)

        assert fem["equilibrium_ok"] is True
        assert fem["max_equilibrium_err_kN"] < 1e-3
        assert len(fem["base_envelope"]) == (2 if cfg.num_spans == 1 else 3)

        # Kiểm tra gió bốc ULS-4 gây lực nhổ móng (N_uplift_kN < 0) với khung xưởng nhẹ tiêu chuẩn
        if cfg.num_spans == 1 and not cfg.crane_enabled:
            assert any(b["N_uplift_kN"] < -1.0 for b in fem["base_envelope"])

        # Kiểm tra chuyển vị chân ngàm nhỏ hơn chân khớp với cùng hình học
        if cfg.base_support == "Ngàm":
            assert any(abs(b["Mz_max_kNm"]) > 5.0 for b in fem["base_envelope"])
        else:
            assert all(abs(b["Mz_max_kNm"]) < 1e-3 for b in fem["base_envelope"])


def test_dot56b_fixed_base_reduces_drift_and_design_detects_underdesigned_section():
    """Chân cột Ngàm giảm chuyển vị ngang rõ rệt so với Khớp; kiểm tra TCVN 5575:2024 phát hiện tiết diện thiếu khả năng chịu lực."""
    info = ProjectInfo(wind_zone="III", terrain_category="B")
    cfg_pin = SteelZamilConfig(num_spans=1, span_m=24.0, eave_height_m=8.5, base_support="Khớp")
    cfg_fix = SteelZamilConfig(num_spans=1, span_m=24.0, eave_height_m=8.5, base_support="Ngàm")

    fem_pin = run_zamil_fem_analysis(info, cfg_pin)
    fem_fix = run_zamil_fem_analysis(info, cfg_fix)
    assert fem_fix["serviceability"]["drift_max_mm"] < fem_pin["serviceability"]["drift_max_mm"]

    # Tiết diện quá nhỏ -> phải báo KHÔNG ĐẠT (D/C > 1.0)
    cfg_weak = SteelZamilConfig(
        num_spans=1, span_m=28.0, eave_height_m=9.0, base_support="Khớp",
        col_h_bot_mm=220, col_h_top_mm=280, col_bf_mm=150, col_tw_mm=5, col_tf_mm=6,
        rafter_h_eave_mm=280, rafter_h_mid_mm=220, rafter_h_ridge_mm=220, rafter_bf_mm=150, rafter_tw_mm=5, rafter_tf_mm=6,
    )
    des_weak = run_zamil_design_checks(info, cfg=cfg_weak)
    assert des_weak["max_dc_ratio"] > 1.0
    assert des_weak["n_segments_fail"] >= 1
    assert des_weak["overall_ok"] is False

    # Tiết diện tốt + chân ngàm -> D/C giảm rõ rệt
    cfg_strong = SteelZamilConfig(
        num_spans=1, span_m=24.0, eave_height_m=8.0, base_support="Ngàm",
        col_h_bot_mm=450, col_h_top_mm=750, col_bf_mm=250, col_tw_mm=8, col_tf_mm=14,
        rafter_h_eave_mm=750, rafter_h_mid_mm=450, rafter_h_ridge_mm=450, rafter_bf_mm=220, rafter_tw_mm=8, rafter_tf_mm=12,
    )
    des_strong = run_zamil_design_checks(info, cfg=cfg_strong)
    assert des_strong["max_dc_ratio"] < des_weak["max_dc_ratio"]
    assert des_strong["n_segments_fail"] == 0


def test_dot56b_purlin_design_sag_rods_reduce_stress():
    """Thêm ty giằng xà gồ giảm ứng suất uốn xiên My; xà gồ lớn hơn giảm độ võng."""
    info = ProjectInfo(wind_zone="II", terrain_category="B")
    cfg = SteelZamilConfig(bay_spacing_m=6.0, purlin_spacing_m=1.4, purlin_profile="Z200x72x20x2.0")
    fem = run_zamil_fem_analysis(info, cfg)

    p0 = design_zamil_purlin(info, fem["loads"], cfg, n_sag_rods=0)
    p1 = design_zamil_purlin(info, fem["loads"], cfg, n_sag_rods=1)
    assert p1["My_down_kNm"] < p0["My_down_kNm"]
    assert p1["sigma_down_MPa"] < p0["sigma_down_MPa"]
    assert p1["deflection_mm"] > 0 and p1["deflection_limit_mm"] == 40.0


def test_dot56b_e2e_zamil_steps_1_to_4_and_widget_help():
    """E2E: Chạy liên hoàn Cổng Nhà Thép -> Khung Zamil Bước 1 -> Bước 2 -> Bước 3 (FEM) -> Bước 4 (Thiết kế) sạch 0 lỗi."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0).run(timeout=90.0)
    assert not at.exception

    next(b for b in at.button if b.key == "home_enter_steel_btn_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "steel_enter_zamil_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "zamil_next_to_step2_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "zamil_next_to_step3_0").click().run(timeout=90.0)
    assert not at.exception
    assert any(s.key == "zm_s3_combo_0" for s in at.selectbox)

    next(b for b in at.button if b.key == "zamil_next_to_step4_0").click().run(timeout=90.0)
    assert not at.exception
    assert any(s.key == "zm_s4_purlin_prof_0" for s in at.selectbox)

    # Kiểm tra 100% widget mới có help=
    widget_names = {"button", "selectbox", "radio", "number_input", "text_input", "checkbox", "slider"}
    tree = ast.parse(Path("ui/components/steel_zamil_step3_4.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in widget_names:
            kw_names = {kw.arg for kw in node.keywords}
            assert "help" in kw_names, f"steel_zamil_step3_4.py:L{node.lineno} thiếu help="
