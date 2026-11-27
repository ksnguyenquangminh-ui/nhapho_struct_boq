"""Kiểm thử độc lập toàn bộ 14 bản vá chuẩn hóa: Nội lực FEM (Bước 3), Thiết kế (Bước 4) & BOQ/BBS (Bước 5-6)."""

from core.analysis.beam_analysis import FrameBuildConfig, analyze_townhouse_frame
from core.analysis.building_analysis import analyze_full_building
from core.analysis.verification import verify_global_equilibrium_all_combos
from core.boq import BOQSettings
from core.boq.concrete_boq import calc_concrete_boq
from core.boq.rebar_boq import calc_rebar_boq
from core.design.beam_design import design_beam
from core.design.foundation_design import design_pile_cap, design_strip_footing
from core.design.slab_design import design_slab_panel
from core.design.stair_design import design_staircase
from core.rebar_bbs_generator import generate_project_bbs_items
from models.geometry_model import SlabPanel
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


def test_wind_gamma_n_scaled_once_not_squared():
    # So sánh lực cắt đáy tổ hợp ULS-6 giữa C2 (γn=1.0) và C3 (γn=1.15):
    # Tỷ số phản lực ngang gió phải bằng đúng 1.15 (không phải 1.15^2 = 1.3225)
    info_c2 = ProjectInfo()
    info_c2.importance_class = "C2 (Nhà ở dân dụng tiêu chuẩn < 7 tầng)"
    info_c2.ensure_story_layouts()
    b2 = analyze_townhouse_frame(info_c2, FrameBuildConfig(direction="Y", axis_index=0))

    info_c3 = ProjectInfo()
    info_c3.importance_class = "C3 (Công trình quan trọng đặc biệt)"
    info_c3.ensure_story_layouts()
    b3 = analyze_townhouse_frame(info_c3, FrameBuildConfig(direction="Y", axis_index=0))

    fx2 = sum(abs(fx) for fx, _, _ in b2.combo_applied_loads["ULS-6"]["nodal"].values())
    fx3 = sum(abs(fx) for fx, _, _ in b3.combo_applied_loads["ULS-6"]["nodal"].values())
    assert fx2 > 0.0
    assert abs((fx3 / fx2) - 1.15) < 0.02


def test_pattern_live_load_and_favorable_dead_load_and_sls3_and_nmin():
    from core.loads.load_combinations import get_standard_combinations

    # 1. Bảng tổ hợp phải hiển thị đủ ULS-1a..1g
    std_codes = {c.code for c in get_standard_combinations(1.0)}
    for req_code in ("ULS-1", "ULS-1a", "ULS-1b", "ULS-1c", "ULS-1d", "ULS-1e", "ULS-1f", "ULS-1g", "ULS-6", "SLS-3"):
        assert req_code in std_codes

    info = ProjectInfo()
    info.ensure_story_layouts()

    # 2. Khung dọc Y (>= 3 nhịp, >= 2 tầng): có đủ cách nhịp, bàn cờ, cách tầng, kề gối giữa & cân bằng 100%
    by = analyze_townhouse_frame(info, FrameBuildConfig(direction="Y", axis_index=0))
    for k_c in ("ULS-1a", "ULS-1b", "ULS-1c", "ULS-1d", "ULS-1e", "ULS-1f", "ULS-1g1", "ULS-1g2"):
        assert k_c in by.combo_solutions
    assert all(c.ok for c in verify_global_equilibrium_all_combos(by, include_sls=True))

    # Chứng minh cơ học: chất tải bàn cờ / cách nhịp cho M+ giữa nhịp lớn hơn ULS-1 chất đầy
    sol_u1 = by.combo_solutions["ULS-1"]
    max_mpos_u1 = max(sol_u1.member_forces[b.member_id].M_max_pos_kNm for b in by.beam_envelopes)
    max_mpos_pat = max(
        by.combo_solutions[c].member_forces[b.member_id].M_max_pos_kNm
        for c in ("ULS-1a", "ULS-1b", "ULS-1c", "ULS-1d")
        for b in by.beam_envelopes
    )
    assert max_mpos_pat > max_mpos_u1

    # 3. Khung ngang X (1 nhịp, >= 2 tầng): có đủ cách tầng lẻ / cách tầng chẵn & cân bằng 100%
    bx = analyze_townhouse_frame(info, FrameBuildConfig(direction="X", axis_index=1))
    assert "ULS-1e" in bx.combo_solutions and "ULS-1f" in bx.combo_solutions
    assert all(c.ok for c in verify_global_equilibrium_all_combos(bx, include_sls=True))

    # 4. ULS-6 dùng 0.9 * TT_std (nhỏ hơn 0.9 * TT_des)
    u6_sum = sum(by.combo_applied_loads["ULS-6"]["udls"].values())
    u1_tt_sum = sum(by.basic_load_cases["TT"]["udls"].values())
    assert u6_sum < 0.9 * u1_tt_sum

    # 5. Cột & gối phải có N_min_kN <= N_max_kN và gió SLS-3 tạo Mx/My_std > 0
    assert all(c.N_min_kN <= c.N_max_kN for c in by.column_envelopes)
    assert all(r.N_min_kN <= r.N_max_kN for r in by.support_envelopes)
    assert any(r.My_std_kNm > 0.0 for r in by.support_envelopes)


def test_balcony_strip_live_load_4kN_m2_tcvn2737():
    # Ban công L = 1.2m: ca dải mép 4.0 kN/m² rộng 0.8m phải cho mô-men > ca đều 2.0 kN/m²
    p_bc = SlabPanel("BC-1", "Tầng 2", 1.2, 4.0, 120, "A1_BAN_CONG", "cong_xon")
    p_st = SlabPanel("ST-1", "Tầng 2", 1.2, 4.0, 120, "I1_SAN_THUONG", "cong_xon")
    r_bc = design_slab_panel(p_bc, "B25", "CB300-V")
    r_st = design_slab_panel(p_st, "B25", "CB300-V")
    assert r_bc.forces.MI_sup_kNm_m > r_st.forces.MI_sup_kNm_m + 1.0


def test_pile_cap_uplift_uses_n_min():
    # Khi N_min nhỏ đi kết hợp mô-men gió lớn -> P_min giảm và kích hoạt tính thép lớp trên chịu nhổ
    cap = design_pile_cap(
        "MC-A1", "A-1", 600.0, 720.0, 140.0, 250, 300, 250, 400.0, 1.5, "B25", "CB400-V",
        Mx_design_kNm=140.0, My_design_kNm=0.0, N_min_design_kN=120.0
    )
    assert cap.P_min_pile_kN < 0.0
    assert cap.M_top_neg_kNm_m > 0.0


def test_boq_and_bbs_fixes_4legs_strip_tank_stairs_and_laps():
    info = ProjectInfo()
    info.ensure_story_layouts()
    res = ProjectResults()

    # Dầm rộng 400mm -> 4 nhánh đai -> BBS phải sinh mục Đai nhánh phụ
    bm4 = design_beam("DC-1-T2", "Tầng 2", 4.5, 400, 500, 80.0, 60.0, 80.0, 120.0, "B25", "CB400-V", "CB240-T").to_dict()
    res.beam_results = [bm4]

    # Móng băng dài 14m (> 11.7m) -> phải cộng nối 40d & bóc đủ trên + dưới + đai theo beam_h_mm
    mb = design_strip_footing("MB-A", "Trục A", 14.0, 4.0, 1600.0, 1950.0, 160.0, 1.5, "B25", "CB400-V", "CB240-T").to_dict()
    res.foundation_results = [mb]

    # Bể ngầm -> BBS phải có đủ thành dài, thành ngắn, đáy/nắp phương L & phương B
    res.aux_results = [
        {
            "kind": "tank", "tank_type": "Bể nước ngầm", "inner_L_m": 2.6, "inner_B_m": 1.6, "inner_H_m": 1.6,
            "volume_m3": 6.66, "wall_thick_mm": 200, "bottom_thick_mm": 250, "top_thick_mm": 150,
            "wall_rebar_label": "Ø10a150", "bottom_rebar_label": "Ø12a150", "top_rebar_label": "Ø10a150",
        }
    ]

    # Cầu thang 1 vế thẳng (không DCN) -> BOQ bê tông & cốt thép không được tính DCN
    st1 = design_staircase("TH-1", "T1-T4", 3.4, 21, 260.0, 1.1, 0.0, 2.4, 130, "B25", "CB300-V", "CB400-V", "CB240-T", stair_type_code="1_ve_thang").to_dict()
    res.stair_results = [st1]

    bbs = generate_project_bbs_items(info, res)
    pos_notes = [it.position_note for it in bbs]
    assert any("Đai nhánh phụ" in p for p in pos_notes)
    assert any("Thép dọc trên (nhịp) Dầm móng băng" in p for p in pos_notes)
    assert any("Thép dọc dưới (gối cột) Dầm móng băng" in p for p in pos_notes)
    assert any("thành ngắn B" in p for p in pos_notes)
    assert any("phương ngắn B" in p for p in pos_notes)

    # Kiểm tra chiều dài thanh móng băng dài > 11.7m đã cộng nối 40d
    mb_long = [it for it in bbs if "Thép dọc trên (nhịp) Dầm móng băng" in it.position_note][0]
    assert mb_long.dims_mm["a"] == int(round(mb["L_m"] * 1000)) - 100
    from core.rebar_bbs_cutting import optimize_rebar_cutting as _opt_cut
    assert any("nối chồng" in n for n in _opt_cut([mb_long])["lap_notes"])

    # Kiểm tra BOQ bê tông & cốt thép chạy sạch với 1_ve_thang + móng băng
    c_items, _ = calc_concrete_boq(info, res, BOQSettings())
    r_items, _ = calc_rebar_boq(info, res, BOQSettings())
    assert len(c_items) > 0 and len(r_items) > 0


def test_basic_load_cases_include_live_patterns():
    info = ProjectInfo()
    info.ensure_story_layouts()

    bx = analyze_townhouse_frame(info, FrameBuildConfig(direction="X", axis_index=1))
    assert "HT_TANG_LE" in bx.basic_load_cases
    assert "HT_TANG_CHAN" in bx.basic_load_cases
    assert "ULS-1e" in bx.basic_load_cases and "ULS-1f" in bx.basic_load_cases
    # Tầng 1 (chỉ số 0 = lẻ) có hoạt tải ở HT_TANG_LE, bằng 0 ở HT_TANG_CHAN
    t1_beams = [m.id for m in bx.members if m.member_type == "beam" and m.story_name == info.stories[0].name]
    assert t1_beams
    assert any(bx.basic_load_cases["HT_TANG_LE"]["udls"].get(bid, 0.0) > 0.0 for bid in t1_beams)
    assert all(bx.basic_load_cases["HT_TANG_CHAN"]["udls"].get(bid, 0.0) == 0.0 for bid in t1_beams)

    by = analyze_townhouse_frame(info, FrameBuildConfig(direction="Y", axis_index=0))
    for k in ("HT_NHIP_LE", "HT_NHIP_CHAN", "HT_BAN_CO_1", "HT_BAN_CO_2", "HT_TANG_LE", "HT_TANG_CHAN", "HT_KE_GOI_1", "ULS-1a", "ULS-1c", "ULS-1g1"):
        assert k in by.basic_load_cases
