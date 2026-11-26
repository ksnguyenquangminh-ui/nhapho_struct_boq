"""Tính toán cốt thép cột chịu nén lệch tâm đối xứng theo TCVN 5574:2018."""

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Tuple

from config.boq_norms import MIN_CONCRETE_COVER_MM
from config.materials import calc_xi_R, get_concrete, get_rebar
from config.rebar_catalog import get_rebar_area_mm2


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
    eccentricity_case: str    # "Lệch tâm lớn" | "Lệch tâm bé"
    As_total_calc_mm2: float
    As_total_req_mm2: float
    rebar_count: int
    rebar_diam_mm: int
    rebar_label: str          # Ví dụ: "4Ø18" hoặc "6Ø18"
    As_total_prov_mm2: float
    mu_total_pct: float
    stirrup_label: str        # Ví dụ: "Ø8a100/200"
    overall_status: str
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _calc_eta_factor(
    N_kN: float,
    e0_mm: float,
    b_mm: int,
    h_mm: int,
    l0_mm: float,
    Eb_MPa: float,
) -> Tuple[float, float]:
    """Tính độ mảnh lambda và hệ số xét ảnh hưởng uốn dọc eta theo TCVN 5574:2018 (Mục 8.1.2.4.3)."""
    lam = l0_mm / (0.288 * h_mm)
    if lam <= 14.0 or N_kN <= 0:
        return round(lam, 1), 1.0

    I_mm4 = b_mm * (h_mm ** 3) / 12.0
    delta_e = max(0.15, min(1.5, e0_mm / h_mm))
    phi_l = 1.5  # Hệ số xét tải trọng dài hạn (an toàn cho nhà phố)
    k_b = 0.15 / (phi_l * (0.3 + delta_e))

    # Kể sơ bộ đóng góp độ cứng cốt thép khoảng 1% tiết diện
    D_Nmm2 = k_b * Eb_MPa * I_mm4 + 0.7 * 200000.0 * (0.01 * b_mm * h_mm * ((0.4 * h_mm) ** 2))
    N_cr_kN = (math.pi ** 2 * D_Nmm2) / (l0_mm ** 2) / 1000.0

    if N_kN >= 0.85 * N_cr_kN:
        return round(lam, 1), 9.99  # Mất ổn định tổng thể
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
    """
    Giải diện tích cốt thép một phía As = As' (mm2) cho cặp nội lực (N, M).
    Trả về: (As_one_face_mm2, lambda, eta, case_name, stability_ok).
    """
    N_N = max(N_kN, 1.0) * 1000.0
    M_Nmm = abs(M_kNm) * 1e6

    # Độ lệch tâm ngẫu nhiên & tĩnh học
    ea_mm = max(l0_mm / 600.0, h_mm / 30.0, 10.0)
    e1_mm = M_Nmm / N_N
    e0_mm = max(e1_mm, ea_mm)

    lam, eta = _calc_eta_factor(N_kN, e0_mm, b_mm, h_mm, l0_mm, Eb_MPa)
    if eta >= 9.0:
        return 0.0, lam, eta, "Mất ổn định dọc", False

    e_mm = eta * e0_mm + 0.5 * h_mm - a_mm
    x1 = N_N / (Rb_MPa * b_mm)

    # Trường hợp 1: Nén lệch tâm lớn (x1 <= xi_R * h0)
    if x1 <= xi_R * h0_mm:
        if x1 >= 2.0 * a_mm:
            num = N_N * e_mm - Rb_MPa * b_mm * x1 * (h0_mm - 0.5 * x1)
            as_face = max(0.0, num / (Rsc_MPa * (h0_mm - a_mm)))
        else:
            e_prime = eta * e0_mm - 0.5 * h_mm + a_mm
            as_face = max(0.0, (N_N * e_prime) / (Rs_MPa * (h0_mm - a_mm)))
        return round(as_face, 1), lam, eta, "Lệch tâm lớn", True

    # Trường hợp 2: Nén lệch tâm bé (x > xi_R * h0)
    # Quét cân bằng lực dọc & mô men theo tương thích biến dạng TCVN 5574:2018
    eps_b2 = 0.0035
    best_as = 1e9
    x_start = xi_R * h0_mm + 1.0
    x_end = float(h_mm)
    steps = 120

    for i in range(steps + 1):
        x = x_start + (x_end - x_start) * (i / steps)
        eps_s = eps_b2 * (0.8 * h0_mm / x - 1.0)
        sigma_s = max(-Rsc_MPa, min(Rs_MPa, Es_MPa * eps_s))  # >0 là kéo, <0 là nén

        denom_n = Rsc_MPa - sigma_s
        as_from_n = (N_N - Rb_MPa * b_mm * x) / denom_n if denom_n > 1e-3 else 1e9
        as_from_m = (N_N * e_mm - Rb_MPa * b_mm * x * (h0_mm - 0.5 * x)) / (Rsc_MPa * (h0_mm - a_mm))
        req = max(0.0, as_from_n, as_from_m)
        if req < best_as:
            best_as = req

    return round(best_as, 1), lam, eta, "Lệch tâm bé", True


def _select_column_rebar(as_total_req_mm2: float, b_mm: int, h_mm: int) -> Tuple[int, int, float, str]:
    """Chọn bố trí thép cột đối xứng thực tế nhà phố (4, 6 hoặc 8 thanh: Ø14..Ø25)."""
    valid_counts = [4, 6] if max(b_mm, h_mm) <= 350 else [4, 6, 8]
    diams = [14, 16, 18, 20, 22, 25]

    candidates = []
    for n in valid_counts:
        for d in diams:
            area = get_rebar_area_mm2(d, n)
            if area >= as_total_req_mm2:
                candidates.append((area, n, d, f"{n}Ø{d}"))

    if candidates:
        candidates.sort(key=lambda x: (x[0], x[1]))
        area, n, d, lbl = candidates[0]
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
    """
    Tính toán & chọn cốt thép cột chịu nén lệch tâm cho danh sách các cặp nội lực (N_kN, M_kNm).
    Tự động chọn cặp nguy hiểm nhất cho diện tích thép lớn nhất.
    """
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
            n_val,
            m_val,
            b_mm,
            h_mm,
            h0_mm,
            a_mm,
            l0_mm,
            conc.Rb,
            conc.Eb,
            rebar.Rs,
            rebar.Rsc,
            rebar.Es,
            xi_r,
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
            col_id=col_id,
            story_name=story_name,
            height_m=height_m,
            b_mm=b_mm,
            h_mm=h_mm,
            N_design_kN=round(best_pair[0], 2),
            M_design_kNm=round(best_pair[1], 2),
            slenderness_lambda=lam,
            eta_factor=eta,
            eccentricity_case=case_name,
            As_total_calc_mm2=0.0,
            As_total_req_mm2=0.0,
            rebar_count=0,
            rebar_diam_mm=0,
            rebar_label="KHÔNG ĐẠT",
            As_total_prov_mm2=0.0,
            mu_total_pct=0.0,
            stirrup_label="-",
            overall_status="KHÔNG ĐẠT (Mất ổn định)",
            note="Lực nén vượt lực tới hạn Ncr — tăng kích thước tiết diện cột",
        )

    # Hàm lượng cốt thép tổng tối thiểu theo độ mảnh (TCVN 5574:2018 Bảng 32, tổng 2 phía)
    if lam < 17:
        mu_min_total = 0.004
    elif lam <= 35:
        mu_min_total = 0.005
    else:
        mu_min_total = 0.006

    as_total_calc = round(2.0 * max_as_face, 1)
    as_total_min = round(mu_min_total * b_mm * h0_mm, 1)
    as_total_req = max(as_total_calc, as_total_min)

    n_bar, d_bar, as_prov, label = _select_column_rebar(as_total_req, b_mm, h_mm)
    mu_total_pct = round((as_prov / (b_mm * h_mm)) * 100.0, 2)

    # Thép đai cột theo cấu tạo TCVN 5574:2018 (d_sw >= max(6, d_max/4); s <= min(15*d_min, 400mm))
    d_stir = 8 if d_bar >= 18 else 6
    s_mid = min(200, int(15 * d_bar))
    s_end = 100  # Gia cường vùng đầu/chân cột
    stirrup_label = f"Ø{d_stir}a{s_end}/{s_mid}"

    note = ""
    if as_prov < as_total_req or mu_total_pct > 6.0:
        status = "KHÔNG ĐẠT"
        note = f"Hàm lượng thép vượt giới hạn ({mu_total_pct}%) — cần tăng tiết diện cột"
    elif mu_total_pct > 3.5:
        status = "CẢNH BÁO (Hàm lượng cao)"
        note = f"μ = {mu_total_pct}% > 3.5%: nên tăng tiết diện cột để dễ đổ bê tông"
    else:
        status = "ĐẠT"

    return ColumnDesignResult(
        col_id=col_id,
        story_name=story_name,
        height_m=height_m,
        b_mm=b_mm,
        h_mm=h_mm,
        N_design_kN=round(best_pair[0], 2),
        M_design_kNm=round(best_pair[1], 2),
        slenderness_lambda=lam,
        eta_factor=eta,
        eccentricity_case=case_name,
        As_total_calc_mm2=as_total_calc,
        As_total_req_mm2=as_total_req,
        rebar_count=n_bar,
        rebar_diam_mm=d_bar,
        rebar_label=label,
        As_total_prov_mm2=as_prov,
        mu_total_pct=mu_total_pct,
        stirrup_label=stirrup_label,
        overall_status=status,
        note=note,
    )