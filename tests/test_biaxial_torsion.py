"""Kiểm thử nâng chuẩn: Móng đơn & Đài cọc lệch tâm 2 phương (N, Mx, My, tới 9 cọc) và Xoắn dầm ban công TCVN 5574:2018."""

from core.design.beam_design import design_beam
from core.design.foundation_design import design_isolated_footing, design_pile_cap


def test_isolated_footing_biaxial_N_Mx_My():
    uni = design_isolated_footing(
        "M1", "A-1", 450.0, 540.0, 35.0, 200, 300, 150.0, 1.5, "B25", "CB400-V", gamma_tb_kN_m3=18.5
    )
    biax = design_isolated_footing(
        "M1", "A-1", 450.0, 540.0, 35.0, 200, 300, 150.0, 1.5, "B25", "CB400-V",
        gamma_tb_kN_m3=18.5, Mx_design_kNm=35.0, My_design_kNm=40.0, Mx_std_kNm=30.0, My_std_kNm=34.0
    )
    assert uni.overall_status == "ĐẠT"
    assert biax.overall_status == "ĐẠT"
    assert biax.Mx_design_kNm == 35.0 and biax.My_design_kNm == 40.0
    assert biax.p_base_min_kPa >= 0.0
    assert biax.R0_allow_kPa == round(1.5 * 150.0, 1)
    assert (biax.L_m * biax.B_m) >= (uni.L_m * uni.B_m)


def test_pile_cap_biaxial_and_expand_up_to_9_piles():
    # Tải lớn ép mở rộng lên > 6 cọc (7..9 cọc) với lệch tâm 2 phương
    cap = design_pile_cap(
        "MC-B2", "B-2", 2100.0, 2550.0, 60.0, 300, 400, 250, 400.0, 1.5, "B25", "CB400-V",
        pile_length_m=15.0, Mx_design_kNm=65.0, My_design_kNm=55.0, gamma_tb_kN_m3=18.5
    )
    assert 7 <= cap.pile_count <= 9
    assert cap.overall_status == "ĐẠT"
    assert cap.P_max_pile_kN <= 1.1 * 400.0
    assert cap.Mx_design_kNm == 65.0 and cap.My_design_kNm == 55.0


def test_beam_torsion_check_tcvn5574():
    # Dầm bình thường không xoắn -> giữ nguyên kết quả
    no_t = design_beam("DC-1", "Tầng 2", 4.0, 200, 400, 45.0, 35.0, 45.0, 65.0, "B25", "CB400-V", "CB240-T")
    assert no_t.overall_status == "ĐẠT"
    assert no_t.torsion.needs_torsion_rebar is False

    # Dầm biên ban công chịu xoắn T = 10 kNm -> tự tăng cường đai kín & thép sườn giữa
    with_t = design_beam(
        "DC-1", "Tầng 2", 4.0, 200, 400, 45.0, 35.0, 45.0, 65.0, "B25", "CB400-V", "CB240-T",
        T_max_kNm=10.0, torsion_note_context="Ban công trước L=1.2m"
    )
    assert with_t.torsion.needs_torsion_rebar is True
    assert with_t.torsion.ok is True
    assert with_t.torsion.Asl_torsion_mm2 > 0.0
    assert "2Ø" in with_t.torsion.side_rebar_label
    assert "đai kín" in with_t.shear.label

    # Xoắn quá lớn vượt giới hạn nén vỡ 0.1*Rb*b^2*h -> báo KHÔNG ĐẠT
    crush_t = design_beam(
        "DC-1", "Tầng 2", 4.0, 200, 400, 45.0, 35.0, 45.0, 65.0, "B25", "CB400-V", "CB240-T",
        T_max_kNm=28.0
    )
    assert crush_t.torsion.ok is False
    assert crush_t.overall_status == "KHÔNG ĐẠT"
