"""Kiểm thử độc lập 6 hạng mục chuẩn hóa Bước 1 (TCVN 2737:2023, TCVN 5574:2018, TCVN 9362:2012, TCVN 10304:2025, TT 34/2026)."""

from config.boq_norms import MIN_CONCRETE_COVER_MM
from config.load_standards import LIVE_LOAD_PRESETS, PILE_IMPORTANCE_FACTORS
from core.design.preliminary_sizing import calc_preliminary_sizing
from core.geotech_soil import calc_bearing_from_geotech, calc_pile_capacity_spt, get_default_geotech_layers
from models.project_model import ProjectInfo, SpecialLoadItem, StoryBeam, StoryConfig, classify_building_grade_tt34


def test_step1_load_standards_tcvn2737_2023_and_cover_outdoor():
    for k, pr in LIVE_LOAD_PRESETS.items():
        assert pr.gamma_f == 1.3, f"{k} phải có gamma_f = 1.3"
    assert LIVE_LOAD_PRESETS["F_GARA_XE_CON"].qk_kN_m2 == 3.5
    assert LIVE_LOAD_PRESETS["I2_MAI_KHONG_SD"].code == "H"
    assert LIVE_LOAD_PRESETS["I2_MAI_KHONG_SD"].qk_kN_m2 == 0.30

    assert MIN_CONCRETE_COVER_MM["slab_outdoor"] == 30
    assert MIN_CONCRETE_COVER_MM["beam_outdoor"] == 30
    assert SpecialLoadItem("SP1", "Bồn nước", 3, "0-0").gamma_f_q == 1.3

    assert PILE_IMPORTANCE_FACTORS["C1 (Công trình cấp thấp / nhà tạm)"] == 1.00
    assert PILE_IMPORTANCE_FACTORS["C2 (Nhà ở dân dụng tiêu chuẩn < 7 tầng)"] == 1.15
    assert PILE_IMPORTANCE_FACTORS["C3 (Công trình quan trọng đặc biệt)"] == 1.20


def test_step1_geotech_cohesive_pile_spt_mud_embed_and_gamma_n():
    clay_layers = [
        {"layer_no": "L1", "name": "Sét dẻo cứng", "soil_type": "Sét / Á sét", "thickness_m": 20.0, "gamma_kN_m3": 19.0, "phi_deg": 18.0, "c_kPa": 25.0, "IL": 0.35, "spt_N": 15}
    ]
    res_clay = calc_pile_capacity_spt(clay_layers, df_m=1.5, pile_len_m=10.0, pile_sec_mm=250, safety_factor=2.5)
    assert 34.0 <= res_clay["Q_tip_kN"] <= 36.5
    assert res_clay["detail_rows"][0]["Ma sát fᵢ (kPa)"] < 70.0

    soft_layers = get_default_geotech_layers(soft_soil=True)
    res_soft = calc_pile_capacity_spt(
        soft_layers, df_m=1.5, pile_len_m=12.0, pile_sec_mm=250,
        importance_class="C2 (Nhà ở dân dụng tiêu chuẩn < 7 tầng)",
    )
    mud_rows = [r for r in res_soft["detail_rows"] if "Bùn" in r["Lớp đất"]]
    assert mud_rows and mud_rows[0]["Ma sát fᵢ (kPa)"] == 0.0
    assert any("bùn sét chảy" in w.lower() for w in res_soft["warnings"])

    res_shallow = calc_pile_capacity_spt(soft_layers, df_m=1.5, pile_len_m=11.5, pile_sec_mm=250)
    assert res_shallow["embed_factor"] < 1.0
    assert any("5d" in w for w in res_shallow["warnings"])

    r_c1 = calc_pile_capacity_spt(soft_layers, 1.5, 14.0, 250, importance_class="C1 (Công trình cấp thấp / nhà tạm)")
    r_c2 = calc_pile_capacity_spt(soft_layers, 1.5, 14.0, 250, importance_class="C2 (Nhà ở dân dụng tiêu chuẩn < 7 tầng)")
    r_c3 = calc_pile_capacity_spt(soft_layers, 1.5, 14.0, 250, importance_class="C3 (Công trình quan trọng đặc biệt)")
    assert r_c1["P_soil_kN"] > r_c2["P_soil_kN"] > r_c3["P_soil_kN"]

    bear = calc_bearing_from_geotech(get_default_geotech_layers(soft_soil=False), df_m=1.5, b_m=1.4)
    assert abs(bear["R_net_kPa"] - max(20.0, round(bear["R_kPa"] - 20.0 * 1.5, 1))) <= 0.15


def test_step1_tt34_tum_exclusion_and_preliminary_sizing_fixes():
    info7 = ProjectInfo()
    info7.stories = [StoryConfig(f"Tầng {i + 1}", 3.3, "A1_PHONG_O", False) for i in range(7)] + [
        StoryConfig("Tầng Tum", 2.8, "I1_SAN_THUONG", True)
    ]
    info7.ensure_story_layouts(force_reset=True)
    info7.stories[-1].bay_modes["0-1"] = "Sàn chính"
    auto_g, crits, _ = classify_building_grade_tt34(info7)
    assert auto_g == "Cấp III"
    assert any("trừ tum/mái ≤ 30%" in c[1] for c in crits)

    info = ProjectInfo()
    info.ensure_story_layouts()
    info.stories[1].bay_modes["0-1"] = "Cầu thang"
    rep = calc_preliminary_sizing(info)
    slab_uids = [el.uid for el in rep.detailed_elements if el.category == "Sàn & Ban công"]
    assert "SLAB:1:0-1" not in slab_uids

    info_dp = ProjectInfo()
    info_dp.grid.x_spans_m = [6.0]
    info_dp.grid.y_spans_m = [6.0]
    info_dp.ensure_story_layouts(force_reset=True)
    rep_no_dp = calc_preliminary_sizing(info_dp)
    h_no_dp = [el.rec_h_mm for el in rep_no_dp.detailed_elements if el.uid == "SLAB:0:0-0"][0]

    info_dp.stories[0].beams.append(
        StoryBeam("DP-TEST", "DP1", "Dầm phụ", 0.0, 3.0, 6.0, 3.0, 200, 350, active=True, is_secondary=True)
    )
    rep_with_dp = calc_preliminary_sizing(info_dp)
    h_with_dp = [el.rec_h_mm for el in rep_with_dp.detailed_elements if el.uid == "SLAB:0:0-0"][0]
    assert h_with_dp < h_no_dp
