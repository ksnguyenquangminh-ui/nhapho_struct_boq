"""Kiểm thử độc lập toàn bộ hạng mục chuẩn hóa Bước 4 (TCVN 5574:2018, TCVN 2737:2023, TCVN 9362:2012)."""

import math

from core.design.advanced_tcvn_checks import check_beam_sls_tcvn5574, check_column_biaxial_tcvn5574
from core.design.aux_elements import design_lintel, design_underground_tank
from core.design.continuous_beam_design import apply_continuous_beam_design_rules
from core.design.foundation_settlement_eccentric import (
    calc_foundation_settlement_tcvn9362,
    design_eccentric_footing_and_strap_beam,
)
from core.design.rebar_user_check import (
    apply_user_beam_override,
    apply_user_column_override,
    apply_user_slab_override,
)
from models.project_model import ProjectInfo, StoryBeam
from ui.pages.p4_rebar_design import _autogenerate_slabs_with_keys


def test_step4_lintel_100mm_shear_and_tank_crack_control():
    # 1. Lanh tô tường 100mm tải lớn phải kiểm tra cắt & không báo sai 2Ø10 khi vượt khả năng
    lin_heavy = design_lintel("LT-H", 2.4, 100, 2.5, 150, "B25", "CB400-V", "CB240-T", slab_line_load_kN_m=25.0)
    assert lin_heavy.overall_status == "KHÔNG ĐẠT"
    assert lin_heavy.bot_rebar != "2Ø10"

    # 2. Bể ngầm chuẩn: đạt đẩy nổi + kiểm tra nứt chống thấm <= 0.20 mm (Bảng 4 TCVN 5574:2018)
    tank = design_underground_tank("BE-1", "Bể tự hoại", 2.6, 1.6, 1.6, 200, 200, 150, groundwater_depth_m=0.8)
    assert tank.a_crc_wall_mm <= 0.20
    assert tank.p_wall_max_kPa > 17.6  # K0=0.55 + hoạt tải γf=1.3 lớn hơn áp lực nước đơn thuần


def test_step4_beam_sls_3term_curvature_and_column_independent_eta_xy():
    # 1. Dầm nứt: độ cong tính đúng Es_red = Es/psi_s + (1/r)_1 - (1/r)_2 + (1/r)_3 (không bị tăng giả độ cứng)
    beam_rec = {
        "beam_id": "DC-A(1-2)-T1",
        "story_name": "Tầng Trệt",
        "span_m": 5.0,
        "b_mm": 200,
        "h_mm": 400,
        "is_continuous": False,
        "top_left": {"moment_kNm": 30.0, "main_count": 2, "main_diam_mm": 16, "add_count": 0, "add_diam_mm": 0, "As_prov_mm2": 402.1},
        "bot_mid": {"moment_kNm": 65.0, "main_count": 3, "main_diam_mm": 16, "add_count": 0, "add_diam_mm": 0, "As_prov_mm2": 603.2},
        "top_right": {"moment_kNm": 30.0, "main_count": 2, "main_diam_mm": 16, "add_count": 0, "add_diam_mm": 0, "As_prov_mm2": 402.1},
    }
    sls = check_beam_sls_tcvn5574(beam_rec, "B25", "CB400-V")
    assert sls["mid"]["cracked"] is True
    assert sls["f_long_mm"] > 10.0  # Dầm 200x400 nhịp 5m chịu M=65 kNm đã nứt phải võng thực > 10 mm

    # 2. Cột b=200 < h=400 cao 4.2m: uốn dọc phương Y (cạnh bé b) phải có eta_y > eta_x
    col_rec = {
        "col_id": "C1-A-T1",
        "story_name": "Tầng Trệt",
        "b_mm": 200,
        "h_mm": 400,
        "height_m": 4.2,
        "rebar_count": 6,
        "rebar_diam_mm": 16,
        "N_design_kN": 650.0,
        "Mx_max_kNm": 35.0,
        "My_max_kNm": 25.0,
        "eta_factor": 1.02,
        "psi_length_factor": 1.0,
    }
    bx = check_column_biaxial_tcvn5574(col_rec, "B25", "CB400-V")
    assert bx["eta_y"] > bx["eta_x"] >= 1.0


def test_step4_strap_beam_shear_tcvn5574_and_settlement_gamma_tb():
    info = ProjectInfo()
    info.ensure_story_layouts()
    fnd = {
        "foundation_id": "M-1-A",
        "axis_id": "1-A",
        "foundation_type": "Móng đơn",
        "L_m": 1.6,
        "B_m": 1.6,
        "Df_m": 1.5,
        "N_std_kN": 280.0,
        "N_design_kN": 340.0,
        "R0_allow_kPa": 180.0,
    }
    # Đà kiềng 250x500 (h0=452mm), B25, CB240-T (Rsw=170): với Ø8a200 sức kháng cắt TCVN 5574 là ~147 kN (không phải 207 kN)
    strap = design_eccentric_footing_and_strap_beam(info, fnd, eccentricity_m=0.55, strap_span_m=4.5, strap_b_mm=250, strap_h_mm=500)
    assert strap["Qu_strap_kN"] < 195.0  # Không bị dư khống +40% như công thức cũ

    # Tính lún móng nông: p_tc phải dùng gamma_tb = 20.0 kN/m³
    st_res = calc_foundation_settlement_tcvn9362(info, fnd)
    assert st_res["S_total_mm"] > 0.0 and st_res["p_gl_kPa"] > 0.0


def test_step4_continuous_beam_keeps_torsion_fail_and_user_overrides_accurate():
    info = ProjectInfo()
    info.ensure_story_layouts()
    # 1. Dầm liên tục phải giữ kết luận KHÔNG ĐẠT nếu torsion.ok == False
    dummy_zone = {"moment_kNm": 20.0, "As_req_mm2": 250.0, "main_count": 2, "main_diam_mm": 16, "add_count": 0, "add_diam_mm": 0, "As_prov_mm2": 402.1, "rebar_label": "2Ø16", "ok": True}
    b1 = {
        "beam_id": "DD-1(A-B)-T1", "story_name": "Tầng Trệt", "beam_type": "Dầm dọc", "axis_label": "Trục 1",
        "span_m": 4.2, "b_mm": 200, "h_mm": 350,
        "top_left": dict(dummy_zone), "bot_mid": dict(dummy_zone), "top_right": dict(dummy_zone),
        "shear": {"V_max_kN": 40.0, "Qu_capacity_kN": 120.0, "label": "Ø8a150", "ok": True},
        "torsion": {"T_max_kNm": 35.0, "ok": False},
        "overall_status": "KHÔNG ĐẠT",
    }
    b2 = {
        "beam_id": "DD-1(B-C)-T1", "story_name": "Tầng Trệt", "beam_type": "Dầm dọc", "axis_label": "Trục 1",
        "span_m": 4.0, "b_mm": 200, "h_mm": 350,
        "top_left": dict(dummy_zone), "bot_mid": dict(dummy_zone), "top_right": dict(dummy_zone),
        "shear": {"V_max_kN": 40.0, "Qu_capacity_kN": 120.0, "label": "Ø8a150", "ok": True},
        "torsion": {"T_max_kNm": 0.0, "ok": True},
        "overall_status": "ĐẠT",
    }
    apply_continuous_beam_design_rules(info, [b1, b2])
    assert b1["is_continuous"] is True
    assert b1["overall_status"] == "KHÔNG ĐẠT"

    # 2. Người dùng tự chọn thép dầm nhỏ hơn moment_kNm phải báo KHÔNG ĐẠT
    b_user = {
        "b_mm": 200, "h_mm": 400,
        "top_left": {"moment_kNm": 10.0, "As_req_mm2": 100.0},
        "bot_mid": {"moment_kNm": 95.0, "As_req_mm2": 100.0},  # cố tình để As_req thấp để kiểm tra riêng Mu >= moment_kNm
        "top_right": {"moment_kNm": 10.0, "As_req_mm2": 100.0},
        "shear": {"V_max_kN": 30.0},
    }
    rep_b = apply_user_beam_override(b_user, (2, 14, 0, 0), (2, 14, 0, 0), (2, 14, 0, 0), 8, 150, 200, 2, "B25", "CB400-V", "CB240-T")
    assert rep_b["passed"] is False

    # 3. Người dùng tự chọn thép cột nhỏ hơn mô-men lệch tâm M phải báo KHÔNG ĐẠT (dù N < Nu đúng tâm)
    c_user = {"b_mm": 200, "h_mm": 300, "height_m": 3.6, "N_design_kN": 300.0, "M_design_kNm": 120.0, "eta_factor": 1.1, "As_total_req_mm2": 100.0}
    rep_c = apply_user_column_override(c_user, 4, 12, 8, 100, 150, "B25", "CB400-V")
    assert rep_c["passed"] is False

    # 4. Người dùng tự chọn thép sàn phải đọc đúng khóa As_req_mm2_m & ghi lại As_prov_mm2_m
    s_user = {
        "thickness_mm": 120,
        "bot_short": {"As_req_mm2_m": 650.0, "M_kNm": 12.0},
        "bot_long": {"As_req_mm2_m": 200.0, "M_kNm": 4.0},
        "top_short": {"As_req_mm2_m": 200.0, "M_kNm": 4.0},
        "top_long": {"As_req_mm2_m": 200.0, "M_kNm": 4.0},
    }
    rep_s = apply_user_slab_override(s_user, {"bot_short": (8, 200), "bot_long": (8, 200), "top_short": (8, 200), "top_long": (8, 200)}, "B25", "CB300-V")
    assert rep_s["passed"] is False
    assert s_user["bot_short"]["As_prov_mm2_m"] > 0.0

    # 5. _autogenerate_slabs_with_keys phải tự động cắt ô sàn khi có Dầm phụ DP
    info_dp = ProjectInfo()
    info_dp.grid.x_spans_m = [5.0]
    info_dp.grid.y_spans_m = [6.0]
    info_dp.stories = [info_dp.stories[0]]
    info_dp.ensure_story_layouts(force_reset=True)
    slabs_no_dp, _ = _autogenerate_slabs_with_keys(info_dp)
    assert len(slabs_no_dp) == 1

    info_dp.stories[0].beams.append(
        StoryBeam("DP-S4", "DP1", "Dầm phụ", 0.0, 3.0, 5.0, 3.0, 200, 350, active=True, is_secondary=True)
    )
    slabs_with_dp, _ = _autogenerate_slabs_with_keys(info_dp)
    assert len(slabs_with_dp) == 2
    assert all(max(s.lx_m, s.ly_m) == 5.0 and min(s.lx_m, s.ly_m) == 3.0 for s in slabs_with_dp)
