"""Kiểm thử hồi quy Đợt 56A: Cổng 2 loại hình Nhà Thép + Hình học/Tiết diện vát & Tải trọng Khung Zamil (TCVN 2737:2023)."""

from __future__ import annotations

import ast
from pathlib import Path

from streamlit.testing.v1 import AppTest

from core.project_profile import WORKSPACE_BRANCH_STEEL
from core.steel.zamil_geometry import (
    build_zamil_geometry_summary,
    calc_i_section_props,
    suggest_preliminary_zamil_sections,
)
from core.steel.zamil_loads import calc_pitched_roof_cpe_tcvn2737, calc_zamil_loads_bundle
from models.project_model import ProjectInfo
from models.steel_zamil_model import SteelZamilConfig
from ui.components.workflow_status import _compute_sigs_light

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"


def test_dot56a_zamil_config_roundtrip_and_townhouse_sig_isolation():
    """SteelZamilConfig lưu/nạp JSON an toàn và không làm thay đổi struct_sig của Nhà Phố."""
    info = ProjectInfo(project_name="Nhà xưởng Zamil 24x48m")
    _, sig_before = _compute_sigs_light(info, [])

    info.steel_zamil.span_m = 28.0
    info.steel_zamil.eave_height_m = 9.5
    info.steel_zamil.num_spans = 2
    info.steel_zamil.crane_enabled = True
    info.steel_zamil.crane_capacity_ton = 10.0

    _, sig_after = _compute_sigs_light(info, [])
    assert sig_before == sig_after

    reloaded = ProjectInfo.from_dict(info.to_dict())
    assert reloaded.steel_zamil.span_m == 28.0
    assert reloaded.steel_zamil.eave_height_m == 9.5
    assert reloaded.steel_zamil.num_spans == 2
    assert reloaded.steel_zamil.crane_enabled is True
    assert reloaded.steel_zamil.crane_capacity_ton == 10.0

    # File cũ không có khóa steel_zamil vẫn nạp mặc định an toàn
    raw_old = info.to_dict()
    raw_old.pop("steel_zamil", None)
    reloaded_old = ProjectInfo.from_dict(raw_old)
    assert reloaded_old.steel_zamil.span_m == 24.0


def test_dot56a_tapered_section_props_and_geometry_summary():
    """Kiểm tra giải tích đặc trưng tiết diện chữ I tổ hợp & tóm tắt hình học 1–2 nhịp."""
    sec = calc_i_section_props("Test", h_mm=600, bf_mm=200, tw_mm=6, tf_mm=10)
    # A = 2*200*10 + 580*6 = 4000 + 3480 = 7480 mm² = 74.8 cm²
    assert abs(sec.area_cm2 - 74.8) < 0.05
    # Ix = (200*600^3 - 194*580^3)/12 = 44589.86 cm4
    expected_ix = (200 * (600 ** 3) - 194 * (580 ** 3)) / 12.0 / 1e4
    assert abs(sec.Ix_cm4 - expected_ix) < 0.2
    assert abs(sec.weight_kg_m - 74.8 * 0.785) < 0.05

    cfg = SteelZamilConfig(num_spans=1, span_m=24.0, eave_height_m=8.0, roof_slope_pct=10.0, bay_spacing_m=6.0, num_bays=8)
    geom = build_zamil_geometry_summary(cfg)
    assert geom["total_width_m"] == 24.0
    assert geom["total_length_m"] == 48.0
    assert abs(geom["ridge_height_m"] - 9.2) < 0.01
    assert geom["frame_main_steel_kg"] > 1500.0
    assert len(geom["sections"]) == 5

    sug = suggest_preliminary_zamil_sections(SteelZamilConfig(span_m=30.0, crane_enabled=True, crane_capacity_ton=10.0))
    assert sug["col_h_top_mm"] >= 800
    assert sug["rafter_h_eave_mm"] >= sug["rafter_h_mid_mm"]


def test_dot56a_zamil_loads_tcvn2737_wind_crane_and_combos():
    """Kiểm tra tải gió 2 mái dốc Cpe/Cpi (bốc mái âm mạnh), tải cầu trục và tổ hợp ULS/SLS."""
    cpe_10 = calc_pitched_roof_cpe_tcvn2737(5.71)
    assert cpe_10["c_pe_H_suction"] < -0.50
    assert cpe_10["c_pe_J_leeward"] < -0.50

    info = ProjectInfo(wind_zone="II", terrain_category="B")
    info.steel_zamil = SteelZamilConfig(
        num_spans=1,
        span_m=24.0,
        eave_height_m=8.0,
        roof_slope_pct=10.0,
        bay_spacing_m=6.0,
        crane_enabled=True,
        crane_capacity_ton=5.0,
    )
    loads = calc_zamil_loads_bundle(info)
    assert loads["dead_load"]["q_roof_d_kN_m"] > loads["dead_load"]["q_roof_k_kN_m"] > 0
    assert loads["live_load"]["q_roof_d_kN_m"] > loads["live_load"]["q_roof_k_kN_m"] > 0

    w_up = loads["wind_cases"][0]
    assert w_up["case_code"] == "W_UPLIFT_X+"
    # Gió bốc mái Cpi=+0.2 phải cho lực hút âm mạnh trên cả mái H và mái J
    assert w_up["q_d_kN_m"]["roof_H"] < -3.0
    assert w_up["q_d_kN_m"]["roof_J"] < -3.0
    assert loads["wind_cases"][1]["q_d_kN_m"]["wall_D"] > w_up["q_d_kN_m"]["wall_D"]

    cr = loads["crane"]
    assert cr["enabled"] is True
    assert cr["D_max_d_kN"] > cr["D_min_d_kN"] > 0
    assert cr["T_max_d_kN"] > 0
    assert any(c["code"] == "ULS-4" for c in loads["combinations"])
    assert any(c["code"] == "ULS-8" for c in loads["combinations"])


def test_dot56a_e2e_steel_portal_two_options_and_zamil_steps_1_2():
    """E2E: Vào Nhà Thép -> thấy cổng 2 lựa chọn (Zamil & Nhà phố Thép) -> vào Zamil Bước 1 & Bước 2 sạch lỗi."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0).run(timeout=90.0)
    assert not at.exception

    # 1. Vào nhánh Thiết kế Nhà Thép -> mặc định hiện cổng 2 lựa chọn
    next(b for b in at.button if b.key == "home_enter_steel_btn_0").click().run(timeout=90.0)
    assert not at.exception
    assert at.session_state["workspace_branch"] == WORKSPACE_BRANCH_STEEL
    assert any(b.key == "steel_enter_zamil_0" for b in at.button)
    assert any(b.key == "steel_enter_multi_0" for b in at.button)

    # 2. Bấm vào Khung Zamil -> mở Bước 1 Hình học
    next(b for b in at.button if b.key == "steel_enter_zamil_0").click().run(timeout=90.0)
    assert not at.exception
    assert at.session_state["steel_submode_0"] == "zamil"
    assert any(n.key == "zm_span_0" for n in at.number_input)

    # 3. Chuyển sang Bước 2 Tải trọng
    next(b for b in at.button if b.key == "zamil_next_to_step2_0").click().run(timeout=90.0)
    assert not at.exception
    assert any(n.key == "zm_dl_roof_0" for n in at.number_input)

    # 4. Chuyển thử sang Bài toán 2 (Nhà phố Khung thép) từ Sidebar
    next(b for b in at.button if b.key == "sb_steel_sub_multi").click().run(timeout=90.0)
    assert not at.exception
    assert at.session_state["steel_submode_0"] == "townhouse_steel"


def test_dot56a_all_new_steel_ui_widgets_have_help():
    """Đảm bảo 100% widget nhập liệu và nút bấm trong giao diện Nhà Thép mới đều có tooltip help=."""
    widget_names = {"button", "selectbox", "radio", "number_input", "text_input", "checkbox", "slider"}
    for rel in ("ui/pages/p_steel_design.py", "ui/components/steel_zamil_step1_2.py"):
        tree = ast.parse(Path(rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in widget_names:
                kw_names = {kw.arg for kw in node.keywords}
                assert "help" in kw_names, f"{rel}:L{node.lineno} widget st.{node.func.attr} thiếu help="
