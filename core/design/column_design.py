"""Tính toán cốt thép cột chịu nén lệch tâm phẳng & lệch tâm xiên 2 phương (N, Mx, My) theo TCVN 5574:2018."""

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Tuple

from config.boq_norms import MIN_CONCRETE_COVER_MM
from config.materials import calc_xi_R, get_concrete, get_rebar
from config.rebar_catalog import get_rebar_area_mm2
from core.design.rebar_spacing_check import check_column_rebar_layout_tcvn


@dataclass
class ColumnDesignResult:
    col_id: str
    story_name: str
    height_m: float
    b_mm: int
    h_mm: int
    N_design_kN: float
    M_design_kNm: float
    slenderness_lambda: float
    eta_factor: float
    eccentricity_case: str
    As_total_calc_mm2: float
    As_total_req_mm2: float
    rebar_count: int
    rebar_diam_mm: int
    rebar_label: str
    As_total_prov_mm2: float
    mu_total_pct: float
    stirrup_label: str
    overall_status: str
    note: str = ""
    clear_spacing_mm: float = 0.0
    spacing_ok: bool = True
    h0_eff_mm: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _calc_eta_factor(
    N_kN: float,
    e0_mm: float,
    b_mm: int,
    h_mm: int,
    l0_mm: float,
    Eb_MPa: float,
    Rb_MPa: float = 14.5,
    a_mm: float = 43.0,
    as_total_mm2: float | None = None,
) -> Tuple[float, float]:
    """Tính độ mảnh lambda và hệ số xét ảnh hưởng uốn dọc eta theo TCVN 5574:2018 (Mục 8.1.2.4.3, CT 103 & 105)."""
    lam = l0_mm / (0.288 * h_mm)
    if lam <= 14.0 or N_kN <= 0:
        return round(lam, 1), 1.0

    I_mm4 = b_mm * (h_mm ** 3) / 12.0
    delta_e_min = max(0.15, 0.5 - 0.01 * (l0_mm / max(h_mm, 1.0)) - 0.01 * Rb_MPa)
    delta_e = max(delta_e_min, min(1.5, e0_mm / h_mm))
    phi_l = 1.5
    k_b = 0.15 / (phi_l * (0.3 + delta_e))

    z_s = max(0.2 * h_mm, 0.5 * h_mm - a_mm)
    as_eff = (
        min(0.035 * b_mm * h_mm, max(0.004 * b_mm * h_mm, float(as_total_mm2)))
        if (as_total_mm2 is not None and float(as_total_mm2) > 0.0)
        else (0.01 * b_mm * h_mm)
    )
    D_Nmm2 = k_b * Eb_MPa * I_mm4 + 0.7 * 200000.0 * (as_eff * (z_s ** 2))
    N_cr_kN = (math.pi ** 2 * D_Nmm2) / (l0_mm ** 2) / 1000.0

    if N_kN >= 0.85 * N_cr_kN:
        return round(lam, 1), 9.99
    eta = 1.0 / (1.0 - N_kN / N_cr_kN)
    return round(lam, 1), round(eta, 3)


def _solve_symmetrical_as_one_face(
    N_kN: float,
    M_kNm: float,
    b_mm: int,
    h_mm: int,
    h0_mm: float,
    a_mm: float,
    l0_mm: float,
    Rb_MPa: float,
    Eb_MPa: float,
    Rs_MPa: float,
    Rsc_MPa: float,
    Es_MPa: float,
    xi_R: float,
) -> Tuple[float, float, float, str, bool]:
    """Giải diện tích cốt thép một phía As = As' (mm2) cho cặp nội lực (N, M), kể cả trường hợp kéo N < 0."""
    if N_kN < -1e-3:
        # Kéo lệch tâm theo TCVN 5574:2018 §8.1.2.3 (không xét uốn dọc: eta = 1.0)
        N_t = abs(float(N_kN)) * 1000.0
        M_Nmm = abs(float(M_kNm)) * 1e6
        ea_mm = max(l0_mm / 600.0, h_mm / 30.0, 10.0)
        e0_t = max(M_Nmm / N_t, ea_mm)
        z_ss = max(50.0, h0_mm - a_mm)
        lam_t = round(l0_mm / (0.288 * h_mm), 1)
        as_face_t = (N_t * (e0_t + 0.5 * h_mm - a_mm)) / (max(Rs_MPa, 1.0) * z_ss)
        case_t = "Kéo lệch tâm bé" if e0_t <= (0.5 * h_mm - a_mm) else "Kéo lệch tâm lớn"
        return round(max(0.0, as_face_t), 1), lam_t, 1.0, case_t, True

    N_N = max(N_kN, 1.0) * 1000.0
    M_Nmm = abs(M_kNm) * 1e6

    ea_mm = max(l0_mm / 600.0, h_mm / 30.0, 10.0)
    e1_mm = M_Nmm / N_N
    e0_mm = max(e1_mm, ea_mm)

    eps_b2 = 0.0035
    x1 = N_N / (Rb_MPa * b_mm)

    def _sigma_s_at(x_val: float) -> float:
        eps_s = eps_b2 * (0.8 * h0_mm / max(x_val, 1e-6) - 1.0)
        return max(-Rsc_MPa, min(Rs_MPa, Es_MPa * eps_s))

    def _solve_x_for_as(as_val: float) -> float:
        lo_x, hi_x = 1e-3, float(h_mm)
        for _ in range(42):
            mid = 0.5 * (lo_x + hi_x)
            n_int = Rb_MPa * b_mm * mid + (Rsc_MPa - _sigma_s_at(mid)) * as_val
            if n_int < N_N:
                lo_x = mid
            else:
                hi_x = mid
        return 0.5 * (lo_x + hi_x)

    def _moment_cap_for_as(as_val: float) -> float:
        x_eq = _solve_x_for_as(as_val)
        return Rb_MPa * b_mm * x_eq * (h0_mm - 0.5 * x_eq) + Rsc_MPa * as_val * (h0_mm - a_mm)

    def _solve_for_eta(eta_v: float) -> Tuple[float, str]:
        e_mm = eta_v * e0_mm + 0.5 * h_mm - a_mm
        if x1 <= xi_R * h0_mm:
            if x1 >= 2.0 * a_mm:
                num = N_N * e_mm - Rb_MPa * b_mm * x1 * (h0_mm - 0.5 * x1)
                as_f = max(0.0, num / (Rsc_MPa * (h0_mm - a_mm)))
            else:
                e_prime = eta_v * e0_mm - 0.5 * h_mm + a_mm
                as_f = max(0.0, (N_N * e_prime) / (Rs_MPa * (h0_mm - a_mm)))
            return as_f, "Lệch tâm lớn"
        denom_h = max(Rsc_MPa - _sigma_s_at(float(h_mm)), 1.0)
        as_lo = max(0.0, (N_N - Rb_MPa * b_mm * float(h_mm)) / denom_h)
        target_m = N_N * e_mm
        if _moment_cap_for_as(as_lo) >= target_m - 1e-3:
            return as_lo, "Lệch tâm bé"
        as_hi = max(as_lo * 2.0 + 500.0, 2000.0)
        while _moment_cap_for_as(as_hi) < target_m and as_hi < 5e5:
            as_hi *= 2.0
        lo_a, hi_a = as_lo, as_hi
        for _ in range(45):
            mid_a = 0.5 * (lo_a + hi_a)
            if _moment_cap_for_as(mid_a) >= target_m:
                hi_a = mid_a
            else:
                lo_a = mid_a
        return hi_a, "Lệch tâm bé"

    lam, eta = _calc_eta_factor(N_kN, e0_mm, b_mm, h_mm, l0_mm, Eb_MPa, Rb_MPa=Rb_MPa, a_mm=a_mm)
    if eta >= 9.0:
        # Thử lại với hàm lượng thép thực tối đa 3.5% trước khi kết luận mất ổn định dọc
        lam_hi, eta_hi = _calc_eta_factor(
            N_kN, e0_mm, b_mm, h_mm, l0_mm, Eb_MPa, Rb_MPa=Rb_MPa, a_mm=a_mm, as_total_mm2=0.035 * b_mm * h_mm
        )
        if eta_hi >= 9.0:
            return 0.0, lam_hi, eta_hi, "Mất ổn định dọc", False
        eta = eta_hi
        lam = lam_hi

    best_as, case_lbl = _solve_for_eta(eta)
    # Hiệu chỉnh 1 vòng độ cứng cốt thép thực theo §8.1.2.4.3 khi cột cần hàm lượng thép > 1.1% và mảnh (η > 1.05)
    if eta > 1.05 and (2.0 * best_as) > 0.011 * b_mm * h_mm:
        lam2, eta2 = _calc_eta_factor(
            N_kN, e0_mm, b_mm, h_mm, l0_mm, Eb_MPa, Rb_MPa=Rb_MPa, a_mm=a_mm, as_total_mm2=2.0 * best_as
        )
        if eta2 < 9.0 and abs(eta2 - eta) > 0.01:
            as2, case2 = _solve_for_eta(eta2)
            # Giữ an toàn: cập nhật lại η theo diện tích thép sau hội tụ
            lam, eta = _calc_eta_factor(
                N_kN, e0_mm, b_mm, h_mm, l0_mm, Eb_MPa, Rb_MPa=Rb_MPa, a_mm=a_mm, as_total_mm2=max(0.01 * b_mm * h_mm, 2.0 * as2)
            )
            if eta < 9.0:
                best_as, case_lbl = _solve_for_eta(eta)
    return round(best_as, 1), lam, eta, case_lbl, True


def _effective_face_ratio(n_bars: int, b_mm: int, h_mm: int) -> float:
    """Tỷ lệ thép nằm ở 2 mép cực trị chịu uốn trong mặt phẳng cạnh h_mm (trừ thanh giữa trục trung hòa của 6Ø/8Ø)."""
    if n_bars <= 4:
        return 1.0
    if n_bars == 6:
        return (4.0 / 6.0) if h_mm >= b_mm else 1.0
    return 6.0 / 8.0


def _select_column_rebar(
    as_total_req_mm2: float,
    b_mm: int,
    h_mm: int,
    as_total_calc_mm2: float | None = None,
) -> Tuple[int, int, float, str]:
    """Chọn bố trí thép cột đối xứng (4, 6 hoặc 8 thanh: Ø14..Ø25) có kể hiệu quả vị trí thanh giữa."""
    valid_counts = [4, 6] if max(b_mm, h_mm) <= 350 else [4, 6, 8]
    diams = [14, 16, 18, 20, 22, 25]
    as_calc_need = float(as_total_calc_mm2) if as_total_calc_mm2 is not None else 0.0

    candidates = []
    for n in valid_counts:
        eff = _effective_face_ratio(n, b_mm, h_mm)
        for d in diams:
            area = get_rebar_area_mm2(d, n)
            if area >= as_total_req_mm2 and (area * eff + 1e-6 >= as_calc_need):
                sp_chk = check_column_rebar_layout_tcvn(b_mm, h_mm, n, d, stirrup_diam_mm=8 if d >= 18 else 6)
                sp_pen = 0 if sp_chk.spacing_ok else 1
                candidates.append((sp_pen, area, n, d, f"{n}Ø{d}"))

    if candidates:
        candidates.sort(key=lambda x: (x[0], x[1], x[2]))
        _, area, n, d, lbl = candidates[0]
        return n, d, round(area, 1), lbl

    max_area = get_rebar_area_mm2(25, valid_counts[-1])
    return valid_counts[-1], 25, max_area, f"{valid_counts[-1]}Ø25 (Cần tăng tiết diện)"


def design_column(
    col_id: str,
    story_name: str,
    height_m: float,
    b_mm: int,
    h_mm: int,
    pairs_N_M: List[Tuple[float, float]],
    concrete_grade: str,
    main_rebar_grade: str,
    psi_length_factor: float = 0.8,
) -> ColumnDesignResult:
    """Tính toán & chọn cốt thép cột chịu nén lệch tâm phẳng cho danh sách các cặp nội lực (N_kN, M_kNm)."""
    conc = get_concrete(concrete_grade)
    rebar = get_rebar(main_rebar_grade)
    xi_r = calc_xi_R(rebar.name)

    cover = MIN_CONCRETE_COVER_MM["column"]
    a_mm = float(cover + 8 + 10)
    h0_mm = float(h_mm - a_mm)
    l0_mm = psi_length_factor * height_m * 1000.0

    best_pair = pairs_N_M[0]
    max_as_face = -1.0
    best_meta = (0.0, 1.0, "Lệch tâm lớn", True)

    for n_val, m_val in pairs_N_M:
        as_face, lam, eta, case_name, stab_ok = _solve_symmetrical_as_one_face(
            n_val, m_val, b_mm, h_mm, h0_mm, a_mm, l0_mm,
            conc.Rb, conc.Eb, rebar.Rs, rebar.Rsc, rebar.Es, xi_r,
        )
        if not stab_ok:
            best_pair = (n_val, m_val)
            best_meta = (lam, eta, case_name, False)
            max_as_face = 0.0
            break
        if as_face > max_as_face:
            max_as_face = as_face
            best_pair = (n_val, m_val)
            best_meta = (lam, eta, case_name, True)

    lam, eta, case_name, stab_ok = best_meta
    if not stab_ok:
        return ColumnDesignResult(
            col_id=col_id, story_name=story_name, height_m=height_m, b_mm=b_mm, h_mm=h_mm,
            N_design_kN=round(best_pair[0], 2), M_design_kNm=round(best_pair[1], 2),
            slenderness_lambda=lam, eta_factor=eta, eccentricity_case=case_name,
            As_total_calc_mm2=0.0, As_total_req_mm2=0.0, rebar_count=0, rebar_diam_mm=0,
            rebar_label="KHÔNG ĐẠT", As_total_prov_mm2=0.0, mu_total_pct=0.0, stirrup_label="-",
            overall_status="KHÔNG ĐẠT (Mất ổn định)",
            note="Lực nén vượt lực tới hạn Ncr — tăng kích thước tiết diện cột",
        )

    mu_min_total = 0.004 if lam < 17 else (0.005 if lam <= 35 else 0.006)
    as_total_calc = round(2.0 * max_as_face, 1)
    as_total_min = round(mu_min_total * b_mm * h0_mm, 1)
    as_total_req = max(as_total_calc, as_total_min)

    n_bar, d_bar, as_prov, label = _select_column_rebar(
        as_total_req, b_mm, h_mm, as_total_calc_mm2=as_total_calc
    )
    eff_r = _effective_face_ratio(n_bar, b_mm, h_mm)
    mu_total_pct = round((as_prov / (b_mm * h_mm)) * 100.0, 2)

    d_stir = 8 if d_bar >= 18 else 6
    s_mid = min(200, int(15 * d_bar))
    s_end = 100
    stirrup_label = f"Ø{d_stir}a{s_end}/{s_mid}"

    col_sp = check_column_rebar_layout_tcvn(b_mm, h_mm, n_bar, d_bar, stirrup_diam_mm=d_stir)
    note = ""
    if not col_sp.spacing_ok:
        status = "KHÔNG ĐẠT"
        note = col_sp.note
    elif as_prov < as_total_req or (as_prov * eff_r + 1e-6 < as_total_calc) or mu_total_pct > 6.0:
        status = "KHÔNG ĐẠT"
        note = f"Hàm lượng thép vượt giới hạn ({mu_total_pct}%) — cần tăng tiết diện cột"
    elif mu_total_pct > 3.5:
        status = "CẢNH BÁO (Hàm lượng cao)"
        note = f"μ = {mu_total_pct}% > 3.5%: nên tăng tiết diện cột để dễ đổ bê tông"
    else:
        status = "ĐẠT"

    return ColumnDesignResult(
        col_id=col_id, story_name=story_name, height_m=height_m, b_mm=b_mm, h_mm=h_mm,
        N_design_kN=round(best_pair[0], 2), M_design_kNm=round(best_pair[1], 2),
        slenderness_lambda=lam, eta_factor=eta, eccentricity_case=case_name,
        As_total_calc_mm2=as_total_calc, As_total_req_mm2=as_total_req,
        rebar_count=n_bar, rebar_diam_mm=d_bar, rebar_label=label,
        As_total_prov_mm2=as_prov, mu_total_pct=mu_total_pct,
        stirrup_label=stirrup_label, overall_status=status, note=note,
        clear_spacing_mm=col_sp.min_clear_mm,
        spacing_ok=col_sp.spacing_ok,
        h0_eff_mm=col_sp.h0_x_mm,
    )


def design_column_biaxial(
    col_id: str,
    story_name: str,
    height_m: float,
    b_mm: int,
    h_mm: int,
    triplets_N_Mx_My: List[Tuple[float, float, float]],
    concrete_grade: str,
    main_rebar_grade: str,
    psi_length_factor: float = 0.8,
) -> ColumnDesignResult:
    """
    Kiểm tra nén lệch tâm xiên 2 phương đồng thời (N, Mx, My) theo phương pháp quy đổi mô-men tương đương
    chuẩn TCVN 5574:2018 (Mục 8.1.2.6):
    - Phương X (uốn trong mặt phẳng cạnh h_mm): M_eq,x = Mx + m0 * My * (h0_x / h0_y), giải trên tiết diện (b, h).
    - Phương Y (uốn trong mặt phẳng cạnh b_mm): M_eq,y = My + m0 * Mx * (h0_y / h0_x), giải trên tiết diện hoán đổi (h, b).
    """
    conc = get_concrete(concrete_grade)
    cover = MIN_CONCRETE_COVER_MM["column"]
    a_mm = float(cover + 8 + 10)
    h0_x = max(50.0, float(h_mm) - a_mm)
    h0_y = max(50.0, float(b_mm) - a_mm)

    pairs_eq_x: List[Tuple[float, float]] = []
    pairs_eq_y: List[Tuple[float, float]] = []
    best_triplet = (0.0, 0.0, 0.0)
    max_m_score = -1.0

    for n_val, mx_val, my_val in triplets_N_Mx_My:
        n_raw = float(n_val)
        n_pos = max(n_raw, 1.0)
        mx = abs(float(mx_val))
        my = abs(float(my_val))
        x1_ratio_x = (max(n_raw, 0.0) * 1000.0) / max(conc.Rb * b_mm * h0_x, 1.0)
        x1_ratio_y = (max(n_raw, 0.0) * 1000.0) / max(conc.Rb * h_mm * h0_y, 1.0)
        m0_x = max(0.4, min(1.0, 1.0 - 0.6 * x1_ratio_x))
        m0_y = max(0.4, min(1.0, 1.0 - 0.6 * x1_ratio_y))

        m_eq_x = mx + m0_x * my * (h0_x / max(h0_y, 1.0))
        m_eq_y = my + m0_y * mx * (h0_y / max(h0_x, 1.0))
        n_pass = n_raw if n_raw < -1e-3 else n_pos
        pairs_eq_x.append((n_pass, round(m_eq_x, 2)))
        pairs_eq_y.append((n_pass, round(m_eq_y, 2)))

        score = max(m_eq_x / max(h0_x, 1.0), m_eq_y / max(h0_y, 1.0))
        if score > max_m_score:
            max_m_score = score
            best_triplet = (round(n_pos, 1), round(mx, 1), round(my, 1))

    if not pairs_eq_x:
        return design_column(
            col_id, story_name, height_m, b_mm, h_mm, [(1.0, 0.0)],
            concrete_grade, main_rebar_grade, psi_length_factor,
        )

    rx_res = design_column(
        col_id, story_name, height_m, b_mm, h_mm, pairs_eq_x,
        concrete_grade, main_rebar_grade, psi_length_factor,
    )
    # Phương Y uốn quanh trục yếu -> chiều cao tiết diện chịu uốn là b_mm, bề rộng là h_mm
    ry_res = design_column(
        col_id, story_name, height_m, h_mm, b_mm, pairs_eq_y,
        concrete_grade, main_rebar_grade, psi_length_factor,
    )
    ry_res.b_mm = b_mm
    ry_res.h_mm = h_mm

    def _rank(r: ColumnDesignResult) -> Tuple[int, float]:
        fail = 1 if "KHÔNG ĐẠT" in r.overall_status else 0
        return (fail, r.As_total_req_mm2)

    gov = max([rx_res, ry_res], key=_rank)
    if best_triplet[1] > 1e-3 and best_triplet[2] > 1e-3:
        gov_dir = "phương X (cạnh h)" if gov is rx_res else "phương Y (cạnh b)"
        biax_txt = (
            f"Lệch tâm xiên 2P (Mx={best_triplet[1]}, My={best_triplet[2]} kNm -> "
            f"M_eq={gov.M_design_kNm} kNm theo {gov_dir})"
        )
        gov.note = f"{gov.note}; {biax_txt}".strip("; ")
    return gov
