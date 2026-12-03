"""Tính toán và bố trí cốt thép dọc, cốt thép đai và kiểm tra xoắn dầm BTCT chuẩn TCVN 5574:2018."""

import math
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Tuple

from config.boq_norms import MIN_CONCRETE_COVER_MM
from config.materials import calc_alpha_R, get_concrete, get_rebar
from config.rebar_catalog import BEAM_COL_DIAMETERS, REBAR_CATALOG, get_rebar_area_mm2
from core.design.rebar_spacing_check import check_beam_rebar_layout_tcvn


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
    h0_eff_mm: float = 0.0
    clear_spacing_mm: float = 0.0
    rebar_layers: int = 1
    spacing_ok: bool = True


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
class BeamTorsionDesign:
    T_max_kNm: float = 0.0
    T_limit_crush_kNm: float = 0.0
    T_crack_kNm: float = 0.0
    needs_torsion_rebar: bool = False
    Asw_torsion_mm2_m: float = 0.0
    Asl_torsion_mm2: float = 0.0
    stirrup_label_combined: str = ""
    side_rebar_label: str = ""
    crush_ratio: float = 0.0
    ok: bool = True
    note: str = "Không chịu xoắn đáng kể"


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
    torsion: BeamTorsionDesign = field(default_factory=BeamTorsionDesign)
    M_left_pos_kNm: float = 0.0
    M_right_pos_kNm: float = 0.0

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
                candidates.append((0, area, 0, n, n, d, 0, 0, f"{n}Ø{d}", True))

    # 2. Phương án kết hợp 2 thanh chủ + thanh tăng cường (chênh tối đa 4mm)
    for d_main in BEAM_COL_DIAMETERS:
        for d_add in BEAM_COL_DIAMETERS:
            if d_add > d_main or (d_main - d_add) > 4:
                continue

            # 2a. Đặt chung HÀNG 1
            for n_add in (1, 2):
                if _fits_single_layer(2, d_main, n_add, d_add, b_mm, is_top):
                    area = get_rebar_area_mm2(d_main, 2) + get_rebar_area_mm2(d_add, n_add)
                    if area >= as_req_mm2:
                        candidates.append(
                            (0, area, 1, 2 + n_add, 2, d_main, n_add, d_add, f"2Ø{d_main}+{n_add}Ø{d_add}", True)
                        )

            # 2b. Tách HÀNG 2 đối xứng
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
            h0_eff_mm=round(check_beam_rebar_layout_tcvn(b_mm, h_mm, n_m, d_m, n_a, d_a, 8, is_top).h0_eff_mm, 1),
            clear_spacing_mm=check_beam_rebar_layout_tcvn(b_mm, h_mm, n_m, d_m, n_a, d_a, 8, is_top).clear_spacing_l1_mm,
            rebar_layers=1 if in_l1 else 2,
            spacing_ok=True,
        )

    alpha_m = (moment_kNm * 1e6) / (Rb_MPa * b_mm * (h0_mm ** 2))
    if alpha_m > alpha_R:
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

    # Kiểm tra khoảng hở thông thủy t0 & tính lại chính xác trọng tâm a_tt, h0_eff khi tách 2 lớp (TCVN 5574:2018 §10.3.1)
    lay_chk = check_beam_rebar_layout_tcvn(b_mm, h_mm, n_m, d_m, n_a, d_a, stirrup_diam_mm=8, is_top=is_top)
    h0_eff = lay_chk.h0_eff_mm
    for _iter in range(2):
        if h0_eff < h0_mm - 0.5 or lay_chk.layers_used >= 2:
            alpha_eff = (moment_kNm * 1e6) / (Rb_MPa * b_mm * (h0_eff ** 2))
            if alpha_eff > alpha_R:
                return BeamFlexureDesign(
                    location=location,
                    moment_kNm=round(moment_kNm, 2),
                    alpha_m=round(alpha_eff, 4),
                    As_calc_mm2=as_calc,
                    As_req_mm2=as_req,
                    rebar_label="KHÔNG ĐẠT (2 lớp vượt αR)",
                    main_count=n_m,
                    main_diam_mm=d_m,
                    add_count=n_a,
                    add_diam_mm=d_a,
                    As_prov_mm2=0.0,
                    mu_pct=0.0,
                    ok=False,
                    note=f"Tách 2 lớp giảm h0 thực={h0_eff:.0f}mm (a_tt={lay_chk.a_eff_mm:.0f}mm) làm αm ({alpha_eff:.3f}) > αR ({alpha_R:.3f}): Cần tăng h dầm",
                    add_in_layer1=False,
                    h0_eff_mm=h0_eff,
                    clear_spacing_mm=lay_chk.clear_spacing_l1_mm,
                    rebar_layers=lay_chk.layers_used,
                    spacing_ok=lay_chk.spacing_ok,
                )
            alpha_m = alpha_eff
            xi_eff = 1.0 - math.sqrt(max(0.0, 1.0 - 2.0 * alpha_eff))
            as_calc_eff = round((xi_eff * Rb_MPa * b_mm * h0_eff) / Rs_MPa, 1)
            as_req_eff = max(as_calc_eff, round(mu_min * b_mm * h0_eff, 1))
            if as_req_eff > as_req:
                as_calc = as_calc_eff
                as_req = as_req_eff
            if as_req > as_prov:
                n_m, d_m, n_a, d_a, as_prov, lbl, in_l1 = _select_beam_longitudinal_rebar(as_req, b_mm, is_top)
                lay_chk = check_beam_rebar_layout_tcvn(b_mm, h_mm, n_m, d_m, n_a, d_a, stirrup_diam_mm=8, is_top=is_top)
                h0_eff = lay_chk.h0_eff_mm
                continue
        break

    in_l1 = (lay_chk.layers_used == 1)
    mu_pct = round(as_prov / (b_mm * h0_eff) * 100.0, 2)
    is_ok = (as_prov >= as_req) and (mu_pct <= 2.5) and lay_chk.spacing_ok
    note = ""
    if not lay_chk.spacing_ok:
        note = lay_chk.note
    elif as_prov < as_req:
        note = "Không đủ chỗ bố trí thép — tăng tiết diện dầm"
    elif mu_pct > 2.5:
        note = f"Hàm lượng thép cao ({mu_pct}% > 2.5%) — nên tăng h dầm"
    elif lay_chk.layers_used == 2:
        note = f"Tách 2 lớp (a_tt={lay_chk.a_eff_mm:.0f}mm, h0={h0_eff:.0f}mm, t0={lay_chk.clear_spacing_l1_mm:.0f}mm)"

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
        h0_eff_mm=h0_eff,
        clear_spacing_mm=lay_chk.clear_spacing_l1_mm,
        rebar_layers=lay_chk.layers_used,
        spacing_ok=lay_chk.spacing_ok,
    )



def _calc_beam_shear_qu_kN(b_mm: int, h0_mm: float, Rbt_MPa: float, q_sw: float) -> float:
    """
    Tính khả năng chịu cắt Qu = min(Qb(c) + Qsw(c0)) theo Mục 8.1.3.3 - TCVN 5574:2018:
    - Xét vết nứt nghiêng c ∈ [h0, 3*h0], với c0 = min(c, 2*h0) cho đóng góp cốt đai Qsw = 0.75*q_sw*c0.
    - Qb(c) = 1.5*Rbt*b*h0^2 / c ∈ [0.5*Rbt*b*h0, 2.5*Rbt*b*h0].
    """
    Mb_Nmm = 1.5 * Rbt_MPa * b_mm * (h0_mm ** 2)
    qb_min_N = 0.5 * Rbt_MPa * b_mm * h0_mm
    qb_max_N = 2.5 * Rbt_MPa * b_mm * h0_mm

    c_opt = math.sqrt(Mb_Nmm / max(0.75 * q_sw, 1e-6))
    c1 = max(h0_mm, min(2.0 * h0_mm, c_opt))
    qb1 = max(qb_min_N, min(qb_max_N, Mb_Nmm / c1))
    qu1 = qb1 + 0.75 * q_sw * c1

    qu2 = qb_min_N + 0.75 * q_sw * (2.0 * h0_mm)

    return round(min(qu1, qu2) / 1000.0, 2)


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

    s_sup_max = min(int(h_mm / 2), 150) if h_mm <= 450 else min(int(h_mm / 3), 300)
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

    # TCVN 5574:2018 Mục 10.3.4: dầm cao h > 300 mm bắt buộc dùng cốt đai tối thiểu Ø8
    options = (
        [(8, 200), (8, 150), (8, 120), (8, 100), (10, 150), (10, 100)]
        if h_mm > 300
        else [(6, 150), (8, 200), (8, 150), (8, 120), (8, 100), (10, 150), (10, 100)]
    )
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

        Qu_kN = _calc_beam_shear_qu_kN(b_mm, h0_mm, Rbt_MPa, q_sw)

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


def _design_beam_torsion(
    T_max_kNm: float,
    V_max_kN: float,
    b_mm: int,
    h_mm: int,
    Rb_MPa: float,
    Rbt_MPa: float,
    Rs_MPa: float,
    Rsw_MPa: float,
    shear_res: BeamShearDesign,
    context_note: str = "",
) -> Tuple[BeamTorsionDesign, BeamShearDesign]:
    """
    Kiểm tra xoắn & cắt-xoắn đồng thời cho dầm biên đỡ ban công công-xôn theo Mục 8.1.4 - TCVN 5574:2018:
    - Kiểm tra nén vỡ dải bê tông giữa các vết nứt xoắn: T / (0.1*Rb*b^2*h) + V / (0.3*Rb*b*h0) <= 1.0
    - Nếu T > 0.25 * T_crc: tính đai kín chịu cắt + xoắn đồng thời và thép dọc chu vi (sườn giữa).
    """
    t_val = max(0.0, float(T_max_kNm))
    b_min = float(min(b_mm, h_mm))
    h_max = float(max(b_mm, h_mm))
    cover = float(MIN_CONCRETE_COVER_MM["beam"])
    h0_mm = float(h_mm - cover - 18.0)

    T_crush_kNm = round(0.1 * Rb_MPa * (b_min ** 2) * h_max / 1e6, 2)
    W_t_mm3 = 0.5 * (b_min ** 2) * (h_max - b_min / 3.0)
    T_crack_kNm = round(Rbt_MPa * W_t_mm3 / 1e6, 2)

    if t_val <= 1e-4:
        return (
            BeamTorsionDesign(
                T_max_kNm=0.0,
                T_limit_crush_kNm=T_crush_kNm,
                T_crack_kNm=T_crack_kNm,
                needs_torsion_rebar=False,
                ok=True,
                note="Không chịu xoắn đáng kể",
            ),
            shear_res,
        )

    Q_crush_kN = max(shear_res.Q_limit_crush_kN, 0.3 * Rb_MPa * b_mm * h0_mm / 1000.0, 1e-6)
    crush_ratio = round((t_val / max(T_crush_kNm, 1e-6)) + (V_max_kN / Q_crush_kN), 3)
    prefix = f"{context_note} • " if context_note else ""

    if t_val <= 0.25 * T_crack_kNm and crush_ratio <= 1.0:
        return (
            BeamTorsionDesign(
                T_max_kNm=round(t_val, 2),
                T_limit_crush_kNm=T_crush_kNm,
                T_crack_kNm=T_crack_kNm,
                needs_torsion_rebar=False,
                stirrup_label_combined=shear_res.label,
                crush_ratio=crush_ratio,
                ok=True,
                note=f"{prefix}T ({t_val:.2f}) ≤ 0.25·Tcrc ({0.25 * T_crack_kNm:.2f} kNm): Không cần tăng cường thép xoắn",
            ),
            shear_res,
        )

    b1 = max(80.0, float(b_mm) - 2.0 * (cover + 4.0))
    h1 = max(120.0, float(h_mm) - 2.0 * (cover + 4.0))
    u1 = 2.0 * (b1 + h1)

    # Cốt đai kín (1 nhánh chu vi) & cốt dọc chịu xoắn theo mô hình dàn không gian (TCVN 5574:2018 Mục 8.1.4.2)
    asw1_t_per_mm = (t_val * 1e6) / (1.8 * b1 * h1 * max(Rsw_MPa, 1.0))
    Asw_t_mm2_m = round(asw1_t_per_mm * 1000.0, 1)
    Asl_t_mm2 = round((t_val * 1e6 * u1) / (1.8 * b1 * h1 * max(Rs_MPa, 1.0)), 1)

    # Chọn thép giá giữa sườn (>= 50% Asl_t, tối thiểu 2Ø12; tự nâng lên 4 thanh khi vượt 2Ø20)
    need_side_as = max(0.5 * Asl_t_mm2, 226.0)
    side_n, side_d = 4, 20
    picked_side = False
    for n_cand, d_list in ((2, (12, 14, 16, 18, 20)), (4, (16, 18, 20))):
        for d_cand in d_list:
            if get_rebar_area_mm2(d_cand, n_cand) >= need_side_as:
                side_n, side_d = n_cand, d_cand
                picked_side = True
                break
        if picked_side:
            break
    side_lbl = f"{side_n}Ø{side_d} (sườn giữa)"

    if crush_ratio > 1.0:
        return (
            BeamTorsionDesign(
                T_max_kNm=round(t_val, 2),
                T_limit_crush_kNm=T_crush_kNm,
                T_crack_kNm=T_crack_kNm,
                needs_torsion_rebar=True,
                Asw_torsion_mm2_m=Asw_t_mm2_m,
                Asl_torsion_mm2=Asl_t_mm2,
                stirrup_label_combined="KHÔNG ĐẠT (Nén vỡ cắt-xoắn)",
                side_rebar_label=side_lbl,
                crush_ratio=crush_ratio,
                ok=False,
                note=f"{prefix}T/T0 + V/Q0 = {crush_ratio:.2f} > 1.0: Nén vỡ bê tông cắt-xoắn — cần tăng b hoặc h dầm",
            ),
            shear_res,
        )

    # Chọn đai kín chịu đồng thời cắt + xoắn (bước đai kín s <= min(u1/8, 150 mm))
    s_t_max = max(100, min(int(u1 / 8.0), 150))
    qb_min_kN = shear_res.Qb_min_kN
    qb_max_kN = 2.5 * Rbt_MPa * b_mm * h0_mm / 1000.0
    Mb_Nmm = 1.5 * Rbt_MPa * b_mm * (h0_mm ** 2)
    legs = shear_res.legs

    chosen_comb = None
    for d_sw, s_sup in [(8, 150), (8, 120), (8, 100), (10, 150), (10, 120), (10, 100), (10, 80)]:
        if s_sup > s_t_max:
            continue
        a1 = REBAR_CATALOG[d_sw].area_mm2
        rem_a1_per_mm = (a1 / s_sup) - asw1_t_per_mm
        if rem_a1_per_mm < 0.0:
            continue
        if V_max_kN <= qb_min_kN:
            qu_rem = max(shear_res.Qu_capacity_kN, qb_min_kN)
            chosen_comb = (d_sw, s_sup, round(qu_rem, 2))
            break
        q_sw_rem = Rsw_MPa * (legs * rem_a1_per_mm)
        if q_sw_rem < 0.25 * Rbt_MPa * b_mm:
            continue
        Qu_kN = _calc_beam_shear_qu_kN(b_mm, h0_mm, Rbt_MPa, q_sw_rem)
        if Qu_kN >= V_max_kN:
            chosen_comb = (d_sw, s_sup, Qu_kN)
            break

    if chosen_comb is None:
        return (
            BeamTorsionDesign(
                T_max_kNm=round(t_val, 2),
                T_limit_crush_kNm=T_crush_kNm,
                T_crack_kNm=T_crack_kNm,
                needs_torsion_rebar=True,
                Asw_torsion_mm2_m=Asw_t_mm2_m,
                Asl_torsion_mm2=Asl_t_mm2,
                stirrup_label_combined="Ø10a80 (KHÔNG ĐẠT)",
                side_rebar_label=side_lbl,
                crush_ratio=crush_ratio,
                ok=False,
                note=f"{prefix}Cắt + xoắn vượt khả năng đai kín Ø10a80 — cần tăng tiết diện dầm",
            ),
            shear_res,
        )

    d_c, s_c, qu_c = chosen_comb
    s_mid_c = min(max(s_c, 150), s_t_max + 50, 200)
    comb_lbl = f"Ø{d_c}a{s_c}/{s_mid_c}"

    # Nâng cấp cốt đai của dầm nếu yêu cầu đai kín xoắn chặt hơn đai cắt đơn thuần
    cur_dens = REBAR_CATALOG[shear_res.stirrup_diam_mm].area_mm2 / max(shear_res.s_support_mm, 1)
    new_dens = REBAR_CATALOG[d_c].area_mm2 / max(s_c, 1)
    updated_shear = shear_res
    if new_dens > cur_dens + 1e-6 or s_c < shear_res.s_support_mm:
        updated_shear = BeamShearDesign(
            V_max_kN=shear_res.V_max_kN,
            Q_limit_crush_kN=shear_res.Q_limit_crush_kN,
            Qb_min_kN=shear_res.Qb_min_kN,
            stirrup_diam_mm=d_c,
            legs=legs,
            s_support_mm=s_c,
            s_midspan_mm=s_mid_c,
            Qu_capacity_kN=qu_c,
            label=f"{comb_lbl} (đai kín)",
            ok=True,
            note=f"Đã tăng cường đai kín chịu đồng thời cắt + xoắn (T={t_val:.1f} kNm)",
        )

    return (
        BeamTorsionDesign(
            T_max_kNm=round(t_val, 2),
            T_limit_crush_kNm=T_crush_kNm,
            T_crack_kNm=T_crack_kNm,
            needs_torsion_rebar=True,
            Asw_torsion_mm2_m=Asw_t_mm2_m,
            Asl_torsion_mm2=Asl_t_mm2,
            stirrup_label_combined=f"{comb_lbl} (đai kín 135°)",
            side_rebar_label=side_lbl,
            crush_ratio=crush_ratio,
            ok=True,
            note=(
                f"{prefix}Đạt cắt-xoắn (T/T0+V/Q0={crush_ratio:.2f} ≤ 1.0) • "
                f"Đai kín {comb_lbl}, bổ sung {side_lbl} (tổng Asl,T={Asl_t_mm2:.0f} mm²)"
            ),
        ),
        updated_shear,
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
    T_max_kNm: float = 0.0,
    torsion_note_context: str = "",
    M_left_pos_kNm: float = 0.0,
    M_right_pos_kNm: float = 0.0,
) -> BeamDesignResult:
    """Thiết kế trọn bộ cốt thép dọc (gối trái, nhịp, gối phải), cốt thép đai & kiểm tra xoắn cho 1 dầm."""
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
    # Kiểm tra mô-men dương tại gối do gió đảo dấu: thép chạy suốt lớp dưới neo vào cột phải đủ chịu M+ gối
    m_sup_pos = max(0.0, float(M_left_pos_kNm or 0.0), float(M_right_pos_kNm or 0.0))
    if m_sup_pos > 1e-3:
        bot_sup = _design_beam_section_flexure(
            "Gối (dương do gió)", m_sup_pos, b_mm, h_mm, conc.Rb, r_main.Rs, alpha_r, is_top=False
        )
        as_main_only = bot_mid.main_count * get_rebar_area_mm2(bot_mid.main_diam_mm)
        if (not bot_sup.ok) or (as_main_only < bot_sup.As_req_mm2 - 1e-6) or (bot_sup.As_req_mm2 > bot_mid.As_req_mm2):
            need_as_bot = max(bot_mid.As_req_mm2, bot_sup.As_req_mm2)
            # Ưu tiên phương án thép chạy suốt neo vào cột (add_count=0) chịu đủ mô-men dương đầu gối
            best_full = None
            for d_cand in BEAM_COL_DIAMETERS:
                if d_cand < 14:
                    continue
                area_1 = get_rebar_area_mm2(d_cand)
                for n_cand in (2, 3, 4, 5, 6):
                    as_c = round(n_cand * area_1, 1)
                    if as_c >= need_as_bot - 1e-6:
                        in_l1_c = _fits_single_layer(n_cand, d_cand, 0, 0, b_mm, is_top=False)
                        if (not in_l1_c) and n_cand < 4:
                            continue
                        best_full = (n_cand, d_cand, as_c, in_l1_c)
                        break
                if best_full is not None:
                    break

            bot_mid.moment_kNm = round(max(float(M_mid_pos_kNm), m_sup_pos), 2)
            bot_mid.alpha_m = round(max(bot_mid.alpha_m, bot_sup.alpha_m), 4)
            bot_mid.As_calc_mm2 = round(max(bot_mid.As_calc_mm2, bot_sup.As_calc_mm2), 1)
            bot_mid.As_req_mm2 = round(need_as_bot, 1)
            if not bot_sup.ok:
                bot_mid.ok = False
                bot_mid.rebar_label = bot_sup.rebar_label
                bot_mid.main_count = bot_sup.main_count
                bot_mid.main_diam_mm = bot_sup.main_diam_mm
                bot_mid.add_count = bot_sup.add_count
                bot_mid.add_diam_mm = bot_sup.add_diam_mm
                bot_mid.As_prov_mm2 = bot_sup.As_prov_mm2
                bot_mid.mu_pct = bot_sup.mu_pct
                bot_mid.add_in_layer1 = bot_sup.add_in_layer1
                sup_note = f"Gió đảo dấu gối (M+gối={m_sup_pos:.1f} > M+nhịp={M_mid_pos_kNm:.1f} kN·m): {bot_sup.note or 'vượt giới hạn tiết diện'}"
            elif best_full is not None:
                n_f, d_f, as_f, in_l1_f = best_full
                h0_u = float(h_mm - (MIN_CONCRETE_COVER_MM["beam"] + 18)) - (0.0 if in_l1_f else 22.0)
                mu_f = round(as_f / (b_mm * h0_u) * 100.0, 2)
                bot_mid.main_count = n_f
                bot_mid.main_diam_mm = d_f
                bot_mid.add_count = 0
                bot_mid.add_diam_mm = 0
                bot_mid.As_prov_mm2 = as_f
                bot_mid.rebar_label = f"{n_f}Ø{d_f}"
                bot_mid.add_in_layer1 = in_l1_f
                bot_mid.mu_pct = mu_f
                bot_mid.ok = (as_f >= need_as_bot - 1e-6) and (mu_f <= 2.5)
                sup_note = f"M+nhịp={M_mid_pos_kNm:.1f} & M+gối(gió)={m_sup_pos:.1f} kN·m → chạy suốt {n_f}Ø{d_f} neo vào cột"
            else:
                bot_mid.ok = False
                sup_note = f"M+gối(gió)={m_sup_pos:.1f} kN·m quá lớn, không đủ bề rộng bố trí thép dưới chạy suốt"
            bot_mid.note = f"{bot_mid.note}; {sup_note}".strip("; ")
    top_right = _design_beam_section_flexure(
        "Gối phải", M_right_neg_kNm, b_mm, h_mm, conc.Rb, r_main.Rs, alpha_r, is_top=True
    )
    shear = _design_beam_shear(V_max_kN, b_mm, h_mm, conc.Rb, conc.Rbt, r_stir.Rsw)
    torsion, shear = _design_beam_torsion(
        T_max_kNm=T_max_kNm,
        V_max_kN=V_max_kN,
        b_mm=b_mm,
        h_mm=h_mm,
        Rb_MPa=conc.Rb,
        Rbt_MPa=conc.Rbt,
        Rs_MPa=r_main.Rs,
        Rsw_MPa=r_stir.Rsw,
        shear_res=shear,
        context_note=torsion_note_context,
    )

    # Bổ sung 25% cốt dọc chịu xoắn Asl,T cho mỗi mặt trên & dưới (50% còn lại đã bố trí ở 2 thanh sườn giữa)
    if torsion.needs_torsion_rebar and torsion.ok and torsion.Asl_torsion_mm2 > 0.0:
        as_t_face = round(0.25 * torsion.Asl_torsion_mm2, 1)
        h0_nom = float(h_mm - (MIN_CONCRETE_COVER_MM["beam"] + 18))
        for sec_obj, is_top_f in ((top_left, True), (bot_mid, False), (top_right, True)):
            if not sec_obj.ok:
                continue
            as_req_comb = round(sec_obj.As_req_mm2 + as_t_face, 1)
            sec_obj.As_req_mm2 = as_req_comb
            if sec_obj.As_prov_mm2 < as_req_comb:
                # Nếu là thép dưới có gió đảo dấu gối (m_sup_pos > 0), ưu tiên giữ toàn bộ chạy suốt neo vào cột
                picked_cont_bot = None
                if (not is_top_f) and m_sup_pos > 1e-3:
                    for d_cand in BEAM_COL_DIAMETERS:
                        if d_cand < 14:
                            continue
                        a1_c = get_rebar_area_mm2(d_cand)
                        for n_cand in (2, 3, 4, 5, 6):
                            as_c = round(n_cand * a1_c, 1)
                            if as_c >= as_req_comb - 1e-6:
                                in_l1_c = _fits_single_layer(n_cand, d_cand, 0, 0, b_mm, is_top=False)
                                if (not in_l1_c) and n_cand < 4:
                                    continue
                                picked_cont_bot = (n_cand, d_cand, 0, 0, as_c, f"{n_cand}Ø{d_cand}", in_l1_c)
                                break
                        if picked_cont_bot is not None:
                            break
                if picked_cont_bot is not None:
                    n_m, d_m, n_a, d_a, as_prov, lbl, in_l1 = picked_cont_bot
                else:
                    n_m, d_m, n_a, d_a, as_prov, lbl, in_l1 = _select_beam_longitudinal_rebar(as_req_comb, b_mm, is_top_f)
                sec_obj.main_count = n_m
                sec_obj.main_diam_mm = d_m
                sec_obj.add_count = n_a
                sec_obj.add_diam_mm = d_a
                sec_obj.As_prov_mm2 = as_prov
                sec_obj.rebar_label = lbl
                sec_obj.add_in_layer1 = in_l1
                h0_u = h0_nom if in_l1 else (h0_nom - 22.0)
                sec_obj.mu_pct = round(as_prov / (b_mm * h0_u) * 100.0, 2)
                sec_obj.ok = (as_prov >= as_req_comb) and (sec_obj.mu_pct <= 2.5)
                extra_n = f"Đã cộng +{as_t_face:.0f} mm² thép dọc xoắn"
                sec_obj.note = f"{sec_obj.note}; {extra_n}".strip("; ")

    all_ok = all([top_left.ok, bot_mid.ok, top_right.ok, shear.ok, torsion.ok])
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
        torsion=torsion,
        M_left_pos_kNm=round(float(M_left_pos_kNm or 0.0), 2),
        M_right_pos_kNm=round(float(M_right_pos_kNm or 0.0), 2),
    )
