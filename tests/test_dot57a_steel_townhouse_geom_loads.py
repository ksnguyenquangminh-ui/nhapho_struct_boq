"""Kiểm thử hồi quy Đợt 57A: Mô hình Nhà phố Khung thép nhiều tầng + Sàn Deck (Bước 1 Hình học & Bước 2 Tải trọng TCVN 2737:2023)."""

from __future__ import annotations

import ast
from pathlib import Path

from streamlit.testing.v1 import AppTest

from core.steel.townhouse_geometry import (
    build_steel_townhouse_geometry,
    get_steel_profile_props,
    suggest_preliminary_steel_townhouse_sections,
)
from core.steel.townhouse_loads import calc_steel_townhouse_loads
from models.project_model import ProjectInfo
from models.steel_townhouse_model import SteelTownhouseConfig
from ui.components.workflow_status import _compute_sigs_light

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"


def test_dot57a_config_roundtrip_and_rc_sig_isolation():
    """SteelTownhouseConfig lưu/nạp JSON an toàn, tương thích ngược tệp cũ và không làm thay đổi struct_sig của Nhà Phố BTCT."""
    info = ProjectInfo(project_name="Nhà phố Khung thép 5 tầng")
    _, sig_before = _compute_sigs_light(info, [])

    info.steel_townhouse.num_stories = 5
    info.steel_townhouse.width_x_m = 6.0
    info.steel_townhouse.col_profile = "H300x300x10x15"
    info.steel_townhouse.slab_total_h_mm = 130

    _, sig_after = _compute_sigs_light(info, [])
    assert sig_before == sig_after

    reloaded = ProjectInfo.from_dict(info.to_dict())
    assert reloaded.steel_townhouse.num_stories == 5
    assert reloaded.steel_townhouse.width_x_m == 6.0
    assert reloaded.steel_townhouse.col_profile == "H300x300x10x15"
    assert reloaded.steel_townhouse.slab_total_h_mm == 130

    raw_old = info.to_dict()
    raw_old.pop("steel_townhouse", None)
    assert ProjectInfo.from_dict(raw_old).steel_townhouse.num_stories == 4


def test_dot57a_profiles_deck_geometry_and_prelim_suggestion():
    """Kiểm tra đặc trưng thép hình H/I & thép hộp SHS, tính nhịp Deck và ước tính khối lượng thép."""
    h250 = get_steel_profile_props("H250x250x9x14")
    assert 85.0 <= h250.area_cm2 <= 95.0
    assert 68.0 <= h250.weight_kg_m <= 75.0

    shs200 = get_steel_profile_props("SHS200x200x8")
    # A = 200^2 - 184^2 = 6144 mm2 = 61.44 cm2
    assert abs(shs200.area_cm2 - 61.44) < 0.05
    assert abs(shs200.Ix_cm4 - shs200.Iy_cm4) < 0.1

    cfg = SteelTownhouseConfig(num_stories=4, width_x_m=5.0, num_bays_x=1, bay_y_m=4.5, num_bays_y=3, sec_beam_count_per_bay=1)
    geom = build_steel_townhouse_geometry(cfg)
    assert geom["total_height_m"] == 14.0
    assert geom["deck_span_m"] == 2.25
    assert geom["n_cols_plan"] == 8
    assert 20.0 <= geom["est_steel_kg_m2"] <= 115.0

    sug = suggest_preliminary_steel_townhouse_sections(SteelTownhouseConfig(num_stories=6, width_x_m=7.0, bay_y_m=6.0))
    assert sug["col_profile"] in ("H350x350x12x19", "H400x400x13x21")
    assert sug["sec_beam_count_per_bay"] == 2


def test_dot57a_deck_loads_and_two_way_story_wind_tcvn2737():
    """Kiểm tra tải sàn Deck (thi công & sử dụng), truyền tải dầm và lực gió tầng 2 phương X–Y."""
    info = ProjectInfo(wind_zone="II", terrain_category="C")
    info.steel_townhouse = SteelTownhouseConfig(num_stories=5, width_x_m=5.0, bay_y_m=4.5, num_bays_y=3)
    loads = calc_steel_townhouse_loads(info)

    dk = loads["deck_loads"]
    assert dk["q_wet_d_kN_m2"] > dk["q_wet_k_kN_m2"] > 3.5
    assert dk["dl_typ_d_kN_m2"] > dk["dl_typ_k_kN_m2"] > 4.0
    assert len(loads["story_wind_rows"]) == 5
    # Mặt hông Y=13.5m dài hơn mặt tiền X=5.0m -> lực cắt đáy gió thổi phương X lớn hơn gió phương Y
    assert loads["wind_meta"]["base_shear_x_d_kN"] > loads["wind_meta"]["base_shear_y_d_kN"] > 10.0
    assert len(loads["combinations"]) == 10


def test_dot57a_e2e_steel_townhouse_steps_1_and_2_and_widget_help():
    """E2E: Cổng Nhà Thép -> Nhà phố Khung thép (Bước 1 -> Bước 2 -> Sidebar 6 mục) sạch 0 lỗi & 100% có help=."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0).run(timeout=90.0)
    assert not at.exception

    next(b for b in at.button if b.key == "home_enter_steel_btn_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "steel_enter_multi_0").click().run(timeout=90.0)
    assert not at.exception
    assert at.session_state["steel_submode_0"] == "townhouse_steel"
    assert any(n.key == "st_wx_0" for n in at.number_input)
    for idx in range(6):
        assert any(b.key == f"sb_multi_mod_{idx}" for b in at.button)

    next(b for b in at.button if b.key == "multi_next_to_step2_0").click().run(timeout=90.0)
    assert not at.exception
    assert any(n.key == "st_fin_0" for n in at.number_input)

    widget_names = {"button", "selectbox", "radio", "number_input", "text_input", "checkbox"}
    tree = ast.parse(Path("ui/components/steel_townhouse_step1_2.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in widget_names:
            kw_names = {kw.arg for kw in node.keywords}
            assert "help" in kw_names, f"steel_townhouse_step1_2.py:L{node.lineno} thiếu help="
