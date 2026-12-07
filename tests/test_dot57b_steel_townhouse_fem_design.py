"""Kiểm thử hồi quy Đợt 57B: Giải FEM 2 phương X–Y, Sàn Deck 2 giai đoạn, Dầm liên hợp Stud & Cột thép 2 phương."""

from __future__ import annotations

import ast
from pathlib import Path

from streamlit.testing.v1 import AppTest

from core.steel.townhouse_design import run_steel_townhouse_design
from core.steel.townhouse_fem import run_steel_townhouse_fem
from models.project_model import ProjectInfo
from models.steel_townhouse_model import SteelTownhouseConfig

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"


def test_dot57b_fem_2way_equilibrium_and_fixed_vs_pinned_drift():
    """FEM 2 phương X–Y bảo toàn cân bằng tĩnh học ΣF=0; chân Ngàm giảm chuyển vị đỉnh rõ rệt so với Khớp."""
    info = ProjectInfo(wind_zone="II", terrain_category="C")
    cfg_fix = SteelTownhouseConfig(num_stories=4, width_x_m=5.0, bay_y_m=4.5, num_bays_y=3, base_support="Ngàm")
    cfg_pin = SteelTownhouseConfig(num_stories=4, width_x_m=5.0, bay_y_m=4.5, num_bays_y=3, base_support="Khớp")

    fem_fix = run_steel_townhouse_fem(info, cfg_fix)
    fem_pin = run_steel_townhouse_fem(info, cfg_pin)

    assert fem_fix["equilibrium_ok"] is True
    assert fem_fix["max_equilibrium_err_kN"] < 1e-3
    assert fem_pin["equilibrium_ok"] is True
    assert fem_fix["serviceability"]["top_drift_x_mm"] < fem_pin["serviceability"]["top_drift_x_mm"]
    assert fem_fix["base_envelope_2way"]["N_comp_max_kN"] > 100.0
    assert fem_fix["base_envelope_2way"]["Mx_max_kNm"] > 5.0


def test_dot57b_deck_2stages_composite_stud_and_biaxial_columns():
    """Kiểm tra Sàn Deck 2 giai đoạn, Dầm liên hợp Stud tăng sức kháng, và phát hiện tiết diện yếu."""
    info = ProjectInfo(wind_zone="II", terrain_category="C")

    # Cấu hình chuẩn có liên hợp đinh Stud
    cfg_ok = SteelTownhouseConfig(
        num_stories=4, width_x_m=5.0, bay_y_m=4.5, num_bays_y=3,
        col_profile="H250x250x9x14", main_beam_profile="I300x150x6.5x9",
        tie_beam_profile="I250x125x6x9", sec_beam_profile="I200x100x5.5x8",
        sec_beam_count_per_bay=1, deck_thick_mm=0.95, slab_total_h_mm=120,
        is_composite=True, stud_diam_mm=19, stud_spacing_mm=200,
    )
    des_comp = run_steel_townhouse_design(info, cfg=cfg_ok)
    assert des_comp["deck"]["stage1_ok"] is True
    assert des_comp["deck"]["stage2_ok"] is True
    assert len(des_comp["column_checks"]) == 4
    assert des_comp["beam_checks"][0]["n_studs_per_beam"] >= 8

    # Tắt liên hợp Stud -> tỷ số bền uốn dầm chính phải tăng lên
    cfg_bare = SteelTownhouseConfig.from_dict({**cfg_ok.to_dict(), "is_composite": False})
    des_bare = run_steel_townhouse_design(info, cfg=cfg_bare)
    assert des_bare["beam_checks"][0]["eta_bending"] >= des_comp["beam_checks"][0]["eta_bending"]

    # Cấu hình quá yếu (nhà 7 tầng dùng cột H150/H200 & nhịp Deck 4.5m không dầm phụ) -> phải báo KHÔNG ĐẠT
    cfg_weak = SteelTownhouseConfig(
        num_stories=7, width_x_m=7.0, bay_y_m=5.0, num_bays_y=3,
        col_profile="H200x200x8x12", main_beam_profile="I200x100x5.5x8",
        sec_beam_count_per_bay=0, deck_thick_mm=0.75, slab_total_h_mm=100,
    )
    des_weak = run_steel_townhouse_design(info, cfg=cfg_weak)
    assert des_weak["overall_ok"] is False
    assert des_weak["deck"]["ok"] is False
    assert des_weak["max_dc_ratio"] > 1.0


def test_dot57b_e2e_steel_townhouse_steps_1_to_4_and_widget_help():
    """E2E: Cổng Nhà Thép -> Nhà phố Khung thép Bước 1 -> 2 -> 3 (FEM 2P) -> 4 (Deck/Dầm/Cột) sạch 0 lỗi & đủ help=."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0).run(timeout=90.0)
    assert not at.exception

    next(b for b in at.button if b.key == "home_enter_steel_btn_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "steel_enter_multi_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "multi_next_to_step2_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "multi_next_to_step3_0").click().run(timeout=90.0)
    assert not at.exception
    assert any(r.key == "st_s3_dir_0" for r in at.radio)

    next(b for b in at.button if b.key == "multi_next_to_step4_0").click().run(timeout=90.0)
    assert not at.exception

    widget_names = {"button", "selectbox", "radio", "number_input", "text_input", "checkbox"}
    tree = ast.parse(Path("ui/components/steel_townhouse_step3_4.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in widget_names:
            kw_names = {kw.arg for kw in node.keywords}
            assert "help" in kw_names, f"steel_townhouse_step3_4.py:L{node.lineno} thiếu help="
