"""Tính toán và bố trí cốt thép dọc, cốt thép đai dầm BTCT chuẩn Mục 10.3.8 - TCVN 5574:2018."""

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, Tuple

from config.boq_norms import MIN_CONCRETE_COVER_MM
from config.materials import calc_alpha_R, get_concrete, get_rebar
from config.rebar_catalog import BEAM_COL_DIAMETERS, REBAR_CATALOG, get_rebar_area_mm2


@dataclass
class BeamFlexureDesign:
    location: str
    moment_kNm: float
    alpha_m: float
    As_calc_mm2: float
    As_req_mm2: float
    rebar_label: str
    main_count: int
    main_diam_mm: int
    add_count: int
    add_diam_mm: int
    As_prov_mm2: float
    mu_pct: float
    ok: bool
    note: str = ""
    add_in_layer1: bool = True  # True: tăng cường nằm chung hàng 1 | False: tách lên hàng 2 đối xứng


@dataclass
class BeamShearDesign:
    V_max_kN: float
    Q_limit_crush_kN: float
    Qb_min_kN: float
    stirrup_diam_mm: int
    legs: int
    s_support_mm: int
    s_midspan_mm: int
    Qu_capacity_kN: float
    label: str
    ok: bool
    note: str = ""


@dataclass
class BeamDesignResult:
    beam_id: str
    story_name: str
    span_m: float
    b_mm: int
    h_mm: int
    top_left: BeamFlexureDesign
    bot_mid: BeamFlexureDesign
    top_right: BeamFlexureDesign
    shear: BeamShearDesign
    overall_status: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _fits_single_layer(
    n_main: int, d_main: int, n_add: int, d_add: int, b_mm: int, is_top: bool
) -> bool:
    """Kiểm tra tổng số thanh (n_main + n_add) có đủ khoảng hở thông thủy đặt chung Hàng 1 (TCVN 5574:2018 Mục 10.3.8)."""
    cover = MIN_CONCRETE_COVER_MM["beam"]
    avail_w = b_mm - 2 * (cover + 8)
    n_tot = n_main + n_add
    if n_tot < 2:
        return False
    d_max = max(d_main, d_add)
    min_clear = max(30, d_max) if is_top else max(25, d_max)
    sum_d = n_main * d_main + n_add * d_add
    clear_spacing = (avail_w - sum_d) / (n_tot - 1)
    return clear_spacing >= min_clear


def _select_beam_longitudinal_rebar(
    as_req_mm2: float, b_mm: int, is_top: bool = False
) -> Tuple[int, int, int, int, float, str, bool]:
    """
    Chọn tổ hợp thanh thép dầm chuẩn cấu tạo TCVN 5574:2018:
    - Ưu tiên đặt chung 1 hàng (2..4 thanh đồng nhất, hoặc 2 chủ + 1..2 tăng cường ở giữa hàng 1).
    - Nếu tách 2 hàng: Hàng 2 bắt buộc >= 2 thanh đối xứng thẳng hàng sát nhánh đai (tuyệt đối không đặt 1 thanh lẻ ở hàng 2).
    - Đường kính chủ và tăng cường chênh nhau tối đa 4mm (2 cấp đường kính).
    Trả về: (main_n, main_d, add_n, add_d, as_prov, label, add_in_layer1).
    """
    candidates = []

    # 1. Phương án 1 lớp đồng đường kính (2..4 thanh)
    for d in BEAM_COL_DIAMETERS:
        for n in (2, 3, 4):
            if not _fits_single_layer(n, d, 0, 0, b_mm, is_top):
                continue
            area = get_rebar_area_mm2(d, n)
            if area >= as_req_mm2:
                # ưu tiên: (tách 2 lớp?, diện tích thừa, phối hợp khác đường kính?, tổng số thanh)
                candidates.append((0, area, 0, n, n, d, 0, 0, f"{n}Ø{d}", True))

    # 2. Phương án kết hợp 2 thanh chủ + thanh tăng cường (chênh tối đa 4mm)
    for d_main in BEAM_COL_DIAMETERS:
        for d_add in BEAM_COL_DIAMETERS:
            if d_add > d_main or (d_main - d_add) > 4:
                continue

            # 2a. Đặt chung HÀNG 1 (ví dụ: 2Ø20 + 1Ø18 đặt chung hàng 1: Ø20 - Ø18 - Ø20)
            for n_add in (1, 2):
                if _fits_single_layer(2, d_main, n_add, d_add, b_mm, is_top):
                    area = get_rebar_area_mm2(d_main, 2) + get_rebar_area_mm2(d_add, n_add)
                    if area >= as_req_mm2:
                        candidates.append(
                            (0, area, 1, 2 + n_add, 2, d_main, n_add, d_add, f"2Ø{d_main}+{n_add}Ø{d_add}", True)
                        )

            # 2b. Tách HÀNG 2 đối xứng (bắt buộc n_add >= 2, trùng trục đứng với hàng 1)
            for n_main in (2, 3):
                if not _fits_single_layer(n_main, d_main, 0, 0, b_mm, is_top):
                    continue
                for n_add in (2, 3):
                    if n_add > n_main:
                        continue
                    if not _fits_single_layer(n_add, d_add, 0, 0, b_mm, is_top):
                        continue
                    area = get_rebar_area_mm2(d_main, n_main) + get_rebar_area_mm2(d_add, n_add)
                    if area >= as_req_mm2:
                        lbl = f"{n_main}Ø{d_main}+{n_add}Ø{d_add} (2 lớp)"
                        candidates.append(
                            (1, area, 1, n_main + n_add, n_main, d_main, n_add, d_add, lbl, False)
                        )

    if candidates:
        candidates.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
        _, area, _, _, n_m, d_m, n_a, d_a, lbl, in_l1 = candidates[0]
        return n_m, d_m, n_a, d_a, round(area, 1), lbl, in_l1

    max_area = get_rebar_area_mm2(25, 4)
    return 2, 25, 2, 25, max_area, "2Ø25+2Ø25 (Cần tăng tiết diện)", False


def _design_beam_section_flexure(
    location: str,
    moment_kNm: float,
    b_mm: int,
    h_mm: int,
    Rb_MPa: float,
    Rs_MPa: float,
    alpha_R: float,
    is_top: bool = False,
) -> BeamFlexureDesign:
    cover = MIN_CONCRETE_COVER_MM["beam"]
    a_mm = cover + 8 + 10
    h0_mm = float(h_mm - a_mm)

    mu_min = 0.001
    as_min = round(mu_min * b_mm * h0_mm, 1)

    if moment_kNm <= 0.01:
        n_m, d_m, n_a, d_a, as_prov, lbl, in_l1 = _select_beam_longitudinal_rebar(as_min, b_mm, is_top)
        return BeamFlexureDesign(
            location=location,
            moment_kNm=0.0,
            alpha_m=0.0,
            As_calc_mm2=0.0,
            As_req_mm2=as_min,
            rebar_label=lbl,
            main_count=n_m,
            main_diam_mm=d_m,
            add_count=n_a,
            add_diam_mm=d_a,
            As_prov_mm2=as_prov,
            mu_pct=round(as_prov / (b_mm * h0_mm) * 100.0, 2),
            ok=True,
            note="Bố trí cấu tạo tối thiểu",
            add_in_layer1=in_l1,
        )

    alpha_m = (moment_kNm * 1e6) / (Rb_MPa * b_mm * (h0_mm ** 2))
    if alpha_m > alpha_R:
        # Giữ tối thiểu 2Ø16 hiển thị sơ đồ cấu tạo nhưng đánh dấu KHÔNG ĐẠT rõ ràng
        return BeamFlexureDesign(
            location=location,
            moment_kNm=round(moment_kNm, 2),
            alpha_m=round(alpha_m, 4),
            As_calc_mm2=0.0,
            As_req_mm2=0.0,
            rebar_label="KHÔNG ĐẠT (Tăng h)",
            main_count=2,
            main_diam_mm=16,
            add_count=0,
            add_diam_mm=0,
            As_prov_mm2=0.0,
            mu_pct=0.0,
            ok=False,
            note=f"αm ({alpha_m:.3f}) > αR ({alpha_R:.3f}): Cần tăng chiều cao h dầm",
            add_in_layer1=True,
        )

    xi = 1.0 - math.sqrt(max(0.0, 1.0 - 2.0 * alpha_m))
    as_calc = round((xi * Rb_MPa * b_mm * h0_mm) / Rs_MPa, 1)
    as_req = max(as_calc, as_min)

    n_m, d_m, n_a, d_a, as_prov, lbl, in_l1 = _select_beam_longitudinal_rebar(as_req, b_mm, is_top)

    # Nếu bố trí 2 lớp, tính kiểm tra lại với h0 thực tế giảm 25mm do trọng tâm thép dịch vào trong
    if not in_l1:
        h0_2l = float(h_mm - (a_mm + 22))
        alpha_2l = (moment_kNm * 1e6) / (Rb_MPa * b_mm * (h0_2l ** 2))
        if alpha_2l <= alpha_R:
            xi_2l = 1.0 - math.sqrt(max(0.0, 1.0 - 2.0 * alpha_2l))
            as_req_2l = max(round((xi_2l * Rb_MPa * b_mm * h0_2l) / Rs_MPa, 1), as_min)
            if as_req_2l > as_prov:
                as_req = as_req_2l
                n_m, d_m, n_a, d_a, as_prov, lbl, in_l1 = _select_beam_longitudinal_rebar(as_req, b_mm, is_top)

    mu_pct = round(as_prov / (b_mm * h0_mm) * 100.0, 2)
    is_ok = (as_prov >= as_req) and (mu_pct <= 2.5)
    note = ""
    if as_prov < as_req:
        note = "Không đủ chỗ bố trí thép — tăng tiết diện dầm"
    elif mu_pct > 2.5:
        note = f"Hàm lượng thép cao ({mu_pct}% > 2.5%) — nên tăng h dầm"

    return BeamFlexureDesign(
        location=location,
        moment_kNm=round(moment_kNm, 2),
        alpha_m=round(alpha_m, 4),
        As_calc_mm2=as_calc,
        As_req_mm2=as_req,
        rebar_label=lbl,
        main_count=n_m,
        main_diam_mm=d_m,
        add_count=n_a,
        add_diam_mm=d_a,
        As_prov_mm2=as_prov,
        mu_pct=mu_pct,
        ok=is_ok,
        note=note,
        add_in_layer1=in_l1,
    )


def _design_beam_shear(
    V_max_kN: float,
    b_mm: int,
    h_mm: int,
    Rb_MPa: float,
    Rbt_MPa: float,
    Rsw_MPa: float,
) -> BeamShearDesign:
    """Tính cốt thép đai chịu cắt theo Mục 8.1.3.3 - TCVN 5574:2018."""
    h0_mm = float(h_mm - MIN_CONCRETE_COVER_MM["beam"] - 18)
    legs = 2 if b_mm <= 350 else 4

    q_crush_kN = round(0.3 * Rb_MPa * b_mm * h0_mm / 1000.0, 2)
    qb_min_kN = round(0.5 * Rbt_MPa * b_mm * h0_mm / 1000.0, 2)
    qb_max_kN = 2.5 * Rbt_MPa * b_mm * h0_mm / 1000.0

    s_sup_max = min(int(h_mm / 2), 300) if h_mm <= 450 else min(int(h_mm / 3), 300)
    s_mid_max = min(int(0.75 * h_mm), 500)
    s_mid_std = 200 if s_mid_max >= 200 else 150

    if V_max_kN > q_crush_kN:
        return BeamShearDesign(
            V_max_kN=round(V_max_kN, 2),
            Q_limit_crush_kN=q_crush_kN,
            Qb_min_kN=qb_min_kN,
            stirrup_diam_mm=8,
            legs=legs,
            s_support_mm=100,
            s_midspan_mm=s_mid_std,
            Qu_capacity_kN=0.0,
            label="KHÔNG ĐẠT",
            ok=False,
            note=f"V_max ({V_max_kN:.1f} kN) > 0.3·Rb·b·h0 ({q_crush_kN:.1f} kN): Tăng tiết diện dầm",
        )

    options = [(6, 150), (8, 200), (8, 150), (8, 120), (8, 100), (10, 150), (10, 100)]
    Mb_Nmm = 1.5 * Rbt_MPa * b_mm * (h0_mm ** 2)

    for d_sw, s_sup in options:
        if s_sup > s_sup_max:
            continue
        Asw_mm2 = legs * REBAR_CATALOG[d_sw].area_mm2
        q_sw = (Rsw_MPa * Asw_mm2) / s_sup

        if V_max_kN <= qb_min_kN:
            s_mid = max(s_sup, s_mid_std)
            return BeamShearDesign(
                V_max_kN=round(V_max_kN, 2),
                Q_limit_crush_kN=q_crush_kN,
                Qb_min_kN=qb_min_kN,
                stirrup_diam_mm=d_sw,
                legs=legs,
                s_support_mm=s_sup,
                s_midspan_mm=s_mid,
                Qu_capacity_kN=qb_min_kN,
                label=f"Ø{d_sw}a{s_sup}/{s_mid}",
                ok=True,
                note="Bê tông đủ chịu cắt, đặt đai theo cấu tạo",
            )

        if q_sw < 0.25 * Rbt_MPa * b_mm:
            continue

        c_opt = math.sqrt(Mb_Nmm / (0.75 * q_sw))
        c_val = max(h0_mm, min(2.0 * h0_mm, c_opt))
        Qb_kN = max(qb_min_kN, min(qb_max_kN, (Mb_Nmm / c_val) / 1000.0))
        Qsw_kN = (0.75 * q_sw * c_val) / 1000.0
        Qu_kN = round(Qb_kN + Qsw_kN, 2)

        if Qu_kN >= V_max_kN:
            s_mid = max(s_sup, s_mid_std)
            return BeamShearDesign(
                V_max_kN=round(V_max_kN, 2),
                Q_limit_crush_kN=q_crush_kN,
                Qb_min_kN=qb_min_kN,
                stirrup_diam_mm=d_sw,
                legs=legs,
                s_support_mm=s_sup,
                s_midspan_mm=s_mid,
                Qu_capacity_kN=Qu_kN,
                label=f"Ø{d_sw}a{s_sup}/{s_mid}",
                ok=True,
                note="Đủ khả năng chịu cắt (Qb + Qsw >= V_max)",
            )

    return BeamShearDesign(
        V_max_kN=round(V_max_kN, 2),
        Q_limit_crush_kN=q_crush_kN,
        Qb_min_kN=qb_min_kN,
        stirrup_diam_mm=10,
        legs=legs,
        s_support_mm=100,
        s_midspan_mm=150,
        Qu_capacity_kN=0.0,
        label="Ø10a100 (KHÔNG ĐẠT)",
        ok=False,
        note="Lực cắt quá lớn vượt quá đai Ø10a100 — cần tăng tiết diện dầm",
    )


def design_beam(
    beam_id: str,
    story_name: str,
    span_m: float,
    b_mm: int,
    h_mm: int,
    M_left_neg_kNm: float,
    M_mid_pos_kNm: float,
    M_right_neg_kNm: float,
    V_max_kN: float,
    concrete_grade: str,
    main_rebar_grade: str,
    stirrup_rebar_grade: str,
) -> BeamDesignResult:
    """Thiết kế trọn bộ cốt thép dọc (gối trái, nhịp, gối phải) và cốt thép đai cho 1 dầm."""
    conc = get_concrete(concrete_grade)
    r_main = get_rebar(main_rebar_grade)
    r_stir = get_rebar(stirrup_rebar_grade)
    alpha_r = calc_alpha_R(r_main.name)

    top_left = _design_beam_section_flexure(
        "Gối trái", M_left_neg_kNm, b_mm, h_mm, conc.Rb, r_main.Rs, alpha_r, is_top=True
    )
    bot_mid = _design_beam_section_flexure(
        "Nhịp", M_mid_pos_kNm, b_mm, h_mm, conc.Rb, r_main.Rs, alpha_r, is_top=False
    )
    top_right = _design_beam_section_flexure(
        "Gối phải", M_right_neg_kNm, b_mm, h_mm, conc.Rb, r_main.Rs, alpha_r, is_top=True
    )
    shear = _design_beam_shear(V_max_kN, b_mm, h_mm, conc.Rb, conc.Rbt, r_stir.Rsw)

    all_ok = all([top_left.ok, bot_mid.ok, top_right.ok, shear.ok])
    return BeamDesignResult(
        beam_id=beam_id,
        story_name=story_name,
        span_m=span_m,
        b_mm=b_mm,
        h_mm=h_mm,
        top_left=top_left,
        bot_mid=bot_mid,
        top_right=top_right,
        shear=shear,
        overall_status="ĐẠT" if all_ok else "KHÔNG ĐẠT",
    )