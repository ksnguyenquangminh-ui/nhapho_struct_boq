"""Thiết kế Móng đơn, Móng băng (TCVN 9362:2012) và Đài cọc ép (TCVN 10304:2025 & TCVN 5574:2018)."""

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Tuple

from config.boq_norms import MIN_CONCRETE_COVER_MM
from config.materials import calc_alpha_R, get_concrete, get_rebar
from config.rebar_catalog import REBAR_CATALOG, get_slab_rebar_area_mm2_per_m

FOUNDATION_REBAR_DIAMS: List[int] = [12, 14, 16, 18, 20]
FOUNDATION_SPACINGS_MM: List[int] = [200, 180, 150, 120, 100]


@dataclass
class FoundationDesignResult:
    foundation_id: str
    axis_id: str
    foundation_type: str        # "Móng đơn" | "Móng băng" | "Móng cọc ép"
    N_std_kN: float
    N_design_kN: float
    M_design_kNm: float
    # Kích thước hình học (phục vụ bóc tách BOQ Giai đoạn 5)
    L_m: float                  # Chiều dài móng/đài (m)
    B_m: float                  # Chiều rộng móng/đài (m)
    H_m: float                  # Chiều cao móng/đài (m)
    Df_m: float                 # Chiều sâu chôn móng (m)
    beam_b_mm: int = 0          # Bề rộng dầm móng băng (nếu là móng băng)
    beam_h_mm: int = 0          # Chiều cao dầm móng băng (nếu là móng băng)
    # Thông số cọc (nếu là móng cọc ép)
    pile_count: int = 0
    pile_section_mm: int = 0
    pile_length_m: float = 0.0
    P_max_pile_kN: float = 0.0
    P_allow_pile_kN: float = 0.0
    # Kiểm tra nền & chọc thủng
    p_base_std_kPa: float = 0.0
    R0_allow_kPa: float = 0.0
    punch_force_kN: float = 0.0
    punch_capacity_kN: float = 0.0
    punch_ok: bool = True
    # Cốt thép đáy móng (dải 1m)
    rebar_x_diam_mm: int = 12
    rebar_x_spacing_mm: int = 150
    rebar_x_label: str = ""
    rebar_y_diam_mm: int = 12
    rebar_y_spacing_mm: int = 150
    rebar_y_label: str = ""
    extra_beam_rebar: str = ""  # Thép dầm móng băng (nếu có)
    overall_status: str = "ĐẠT"
    note: str = ""
    # Rọ thép móng cọc (Lưới thép lớp trên, Đai vòng mặt bên, Râu đầu cọc ngàm 100mm & Chân chó kê)
    has_top_cage: bool = False
    M_top_neg_kNm_m: float = 0.0
    top_rebar_x_diam_mm: int = 0
    top_rebar_x_spacing_mm: int = 0
    top_rebar_x_label: str = ""
    top_rebar_y_diam_mm: int = 0
    top_rebar_y_spacing_mm: int = 0
    top_rebar_y_label: str = ""
    side_hoop_diam_mm: int = 0
    side_hoop_spacing_mm: int = 0
    side_hoop_layers: int = 0
    side_hoop_label: str = ""
    pile_dowel_diam_mm: int = 0
    pile_dowel_count_per_pile: int = 0
    pile_dowel_anchor_mm: int = 0
    pile_dowel_label: str = ""
    chair_bar_diam_mm: int = 0
    chair_bar_count: int = 0
    chair_bar_label: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _round_up_step(val: float, step: float = 0.1) -> float:
    return round(math.ceil(val / step - 1e-9) * step, 2)


def _select_footing_rebar_1m(
    moment_kNm_m: float,
    h0_mm: float,
    Rb_MPa: float,
    Rs_MPa: float,
    alpha_R: float,
    min_diam: int = 12,
) -> Tuple[int, int, str, bool]:
    """Tính & chọn cốt thép chịu uốn đáy móng/đài trên dải rộng 1m (TCVN 5574:2018)."""
    b_mm = 1000.0
    as_min = 0.001 * b_mm * h0_mm  # Tối thiểu 0.1%

    if moment_kNm_m <= 0.1:
        as_req = as_min
    else:
        alpha_m = (moment_kNm_m * 1e6) / (Rb_MPa * b_mm * (h0_mm ** 2))
        if alpha_m > alpha_R:
            return 20, 100, "KHÔNG ĐẠT (Tăng H móng)", False
        xi = 1.0 - math.sqrt(max(0.0, 1.0 - 2.0 * alpha_m))
        as_calc = (xi * Rb_MPa * b_mm * h0_mm) / Rs_MPa
        as_req = max(as_calc, as_min)

    diams = [d for d in FOUNDATION_REBAR_DIAMS if d >= min_diam]
    candidates = []
    for d in diams:
        for s in FOUNDATION_SPACINGS_MM:
            as_prov = get_slab_rebar_area_mm2_per_m(d, s)
            if as_prov >= as_req:
                weight_m2 = REBAR_CATALOG[d].weight_kg_per_m * (1000.0 / s)
                candidates.append((weight_m2, d, s))

    if candidates:
        candidates.sort(key=lambda x: (x[0], x[1]))
        _, d_opt, s_opt = candidates[0]
        return d_opt, s_opt, f"Ø{d_opt}a{s_opt}", True

    return 20, 100, "Ø20a100 (Vượt giới hạn)", False


def design_isolated_footing(
    foundation_id: str,
    axis_id: str,
    N_std_kN: float,
    N_design_kN: float,
    M_design_kNm: float,
    col_b_mm: int,
    col_h_mm: int,
    R0_kPa: float,
    Df_m: float,
    concrete_grade: str,
    rebar_grade: str,
    gamma_tb_kN_m3: float = 20.0,
) -> FoundationDesignResult:
    """Thiết kế Móng đơn BTCT chịu tải lệch tâm theo TCVN 9362:2012 & TCVN 5574:2018."""
    conc = get_concrete(concrete_grade)
    rebar = get_rebar(rebar_grade)
    alpha_r = calc_alpha_R(rebar.name)
    cover = MIN_CONCRETE_COVER_MM["foundation_with_lean"]

    # 1. Xác định sơ bộ diện tích đáy móng (kể đến hệ số lệch tâm ~1.15)
    net_allow_kPa = max(25.0, R0_kPa - gamma_tb_kN_m3 * Df_m)
    a_req_m2 = (1.15 * N_std_kN) / net_allow_kPa

    # Tỷ lệ L/B gần bằng tỷ lệ cạnh cột (tối thiểu 1.0m x 1.0m)
    ratio = max(1.0, min(1.5, col_h_mm / max(col_b_mm, 100)))
    B_m = max(1.0, _round_up_step(math.sqrt(a_req_m2 / ratio), 0.1))
    L_m = max(1.0, _round_up_step(B_m * ratio, 0.1))

    # Kiểm tra & tăng kích thước nếu áp lực đáy vượt R0
    M_std_kNm = abs(M_design_kNm) / 1.15
    for _ in range(15):
        A_m2 = L_m * B_m
        W_m3 = B_m * (L_m ** 2) / 6.0
        p_tb = N_std_kN / A_m2 + gamma_tb_kN_m3 * Df_m
        p_max = p_tb + (M_std_kNm / W_m3)
        if p_tb <= R0_kPa and p_max <= 1.2 * R0_kPa:
            break
        B_m = round(B_m + 0.1, 2)
        L_m = round(L_m + 0.1, 2)

    A_m2 = L_m * B_m
    W_m3 = B_m * (L_m ** 2) / 6.0
    p_tb_std = round(N_std_kN / A_m2 + gamma_tb_kN_m3 * Df_m, 1)
    p_max_std = round(p_tb_std + M_std_kNm / W_m3, 1)
    soil_ok = (p_tb_std <= R0_kPa) and (p_max_std <= 1.2 * R0_kPa)

    # 2. Chọn chiều cao móng H và kiểm tra chọc thủng (TCVN 5574:2018 Mục 8.1.5)
    p_net_tt = N_design_kN / A_m2 + abs(M_design_kNm) / W_m3
    H_m = max(0.4, _round_up_step((max(L_m, B_m) - min(col_b_mm, col_h_mm) / 1000.0) / 4.0, 0.05))
    punch_ok = False
    punch_force = 0.0
    punch_cap = 0.0

    for _ in range(12):
        h0_mm = H_m * 1000.0 - cover - 15.0
        h0_m = h0_mm / 1000.0
        b_c = col_b_mm / 1000.0
        h_c = col_h_mm / 1000.0

        # Diện tích đáy tháp chọc thủng nằm trong đáy móng
        a_pyr = min(L_m, h_c + 2.0 * h0_m) * min(B_m, b_c + 2.0 * h0_m)
        punch_force = round(max(0.0, (N_design_kN / A_m2) * max(0.0, A_m2 - a_pyr)), 1)
        u_tb_mm = 2.0 * (col_b_mm + col_h_mm + 2.0 * h0_mm)
        punch_cap = round((conc.Rbt * u_tb_mm * h0_mm) / 1000.0, 1)

        if punch_force <= punch_cap:
            punch_ok = True
            break
        H_m = round(H_m + 0.05, 2)

    # 3. Tính thép chịu uốn 2 phương tại mép cột
    h0_x_mm = H_m * 1000.0 - cover - 8.0
    h0_y_mm = H_m * 1000.0 - cover - 22.0
    l_cant_x = max(0.0, (L_m - col_h_mm / 1000.0) / 2.0)
    l_cant_y = max(0.0, (B_m - col_b_mm / 1000.0) / 2.0)

    M_x = 0.5 * p_net_tt * (l_cant_x ** 2)
    M_y = 0.5 * (N_design_kN / A_m2) * (l_cant_y ** 2)

    dx, sx, lbl_x, ok_x = _select_footing_rebar_1m(M_x, h0_x_mm, conc.Rb, rebar.Rs, alpha_r, min_diam=12)
    dy, sy, lbl_y, ok_y = _select_footing_rebar_1m(M_y, h0_y_mm, conc.Rb, rebar.Rs, alpha_r, min_diam=12)

    notes = []
    if not soil_ok:
        notes.append(f"Áp lực đất p_max={p_max_std} kPa vượt giới hạn — nên đổi sang Móng băng/Cọc ép")
    if not punch_ok:
        notes.append("Không đạt chọc thủng — cần tăng chiều cao móng H")
    if not (ok_x and ok_y):
        notes.append("Thép chịu uốn vượt giới hạn — tăng H móng")

    status = "ĐẠT" if (soil_ok and punch_ok and ok_x and ok_y) else "KHÔNG ĐẠT"
    return FoundationDesignResult(
        foundation_id=foundation_id,
        axis_id=axis_id,
        foundation_type="Móng đơn",
        N_std_kN=round(N_std_kN, 1),
        N_design_kN=round(N_design_kN, 1),
        M_design_kNm=round(M_design_kNm, 1),
        L_m=L_m,
        B_m=B_m,
        H_m=H_m,
        Df_m=Df_m,
        p_base_std_kPa=p_max_std,
        R0_allow_kPa=round(1.2 * R0_kPa, 1),
        punch_force_kN=punch_force,
        punch_capacity_kN=punch_cap,
        punch_ok=punch_ok,
        rebar_x_diam_mm=dx,
        rebar_x_spacing_mm=sx,
        rebar_x_label=lbl_x,
        rebar_y_diam_mm=dy,
        rebar_y_spacing_mm=sy,
        rebar_y_label=lbl_y,
        overall_status=status,
        note="; ".join(notes) if notes else "Thỏa mãn nền, chọc thủng & chịu uốn",
    )


def design_strip_footing(
    foundation_id: str,
    axis_id: str,
    total_length_m: float,
    avg_span_m: float,
    total_N_std_kN: float,
    total_N_design_kN: float,
    R0_kPa: float,
    Df_m: float,
    concrete_grade: str,
    rebar_grade: str,
    stirrup_grade: str,
    gamma_tb_kN_m3: float = 20.0,
) -> FoundationDesignResult:
    """Thiết kế Móng băng 1 phương chạy dọc hàng cột (cánh móng + dầm móng)."""
    from core.design.beam_design import design_beam

    conc = get_concrete(concrete_grade)
    rebar = get_rebar(rebar_grade)
    alpha_r = calc_alpha_R(rebar.name)
    cover = MIN_CONCRETE_COVER_MM["foundation_with_lean"]

    L_strip = max(total_length_m + 1.0, 2.0)  # Kể 2 đầu vươn công xôn 0.5m
    q_std_kN_m = total_N_std_kN / L_strip
    q_des_kN_m = total_N_design_kN / L_strip

    net_allow = max(25.0, R0_kPa - gamma_tb_kN_m3 * Df_m)
    B_m = max(1.0, _round_up_step((1.05 * q_std_kN_m) / net_allow, 0.1))
    p_std = round(q_std_kN_m / B_m + gamma_tb_kN_m3 * Df_m, 1)
    soil_ok = p_std <= R0_kPa

    # Tiết diện dầm móng & chiều dày cánh móng
    beam_b = 300
    beam_h = max(600, int(_round_up_step(avg_span_m / 6.0, 0.1) * 1000))
    H_wing_m = max(0.30, _round_up_step((B_m - beam_b / 1000.0) / 5.0, 0.05))

    # 1. Tính thép ngang cánh móng băng (ngàm tại mép dầm móng)
    l_wing = max(0.0, (B_m - beam_b / 1000.0) / 2.0)
    p_net_tt = q_des_kN_m / B_m
    M_wing = 0.5 * p_net_tt * (l_wing ** 2)
    h0_wing = H_wing_m * 1000.0 - cover - 8.0
    dx, sx, lbl_wing, ok_wing = _select_footing_rebar_1m(
        M_wing, h0_wing, conc.Rb, rebar.Rs, alpha_r, min_diam=12
    )

    # Kiểm tra cắt tại mép dầm móng
    V_wing = round(p_net_tt * l_wing, 1)
    Qb_wing = round((0.5 * conc.Rbt * 1000.0 * h0_wing) / 1000.0, 1)
    shear_wing_ok = V_wing <= Qb_wing

    # 2. Tính thép dọc dầm móng băng (sơ đồ dầm liên tục ngược chịu phản lực đất q_des)
    M_beam_sup = round(q_des_kN_m * (avg_span_m ** 2) / 10.0, 1)
    M_beam_mid = round(q_des_kN_m * (avg_span_m ** 2) / 12.0, 1)
    V_beam = round(0.55 * q_des_kN_m * avg_span_m, 1)

    beam_res = design_beam(
        beam_id=f"DM-{axis_id}",
        story_name="Móng",
        span_m=avg_span_m,
        b_mm=beam_b,
        h_mm=beam_h,
        M_left_neg_kNm=M_beam_sup,
        M_mid_pos_kNm=M_beam_mid,
        M_right_neg_kNm=M_beam_sup,
        V_max_kN=V_beam,
        concrete_grade=concrete_grade,
        main_rebar_grade=rebar_grade,
        stirrup_rebar_grade=stirrup_grade,
    )

    extra_lbl = (
        f"Dầm {beam_b}×{beam_h}: Trên {beam_res.top_left.rebar_label} / "
        f"Dưới {beam_res.bot_mid.rebar_label} | Đai {beam_res.shear.label}"
    )

    all_ok = soil_ok and ok_wing and shear_wing_ok and (beam_res.overall_status == "ĐẠT")
    notes = []
    if not soil_ok:
        notes.append("Áp lực vượt R0 — cần tăng bề rộng B hoặc chuyển sang Móng cọc")
    if not shear_wing_ok:
        notes.append("Cánh móng không đạt cắt — tăng chiều dày cánh móng")
    if beam_res.overall_status != "ĐẠT":
        notes.append("Dầm móng không đạt — cần tăng chiều cao dầm móng")

    return FoundationDesignResult(
        foundation_id=foundation_id,
        axis_id=axis_id,
        foundation_type="Móng băng",
        N_std_kN=round(total_N_std_kN, 1),
        N_design_kN=round(total_N_design_kN, 1),
        M_design_kNm=M_beam_sup,
        L_m=round(L_strip, 2),
        B_m=B_m,
        H_m=H_wing_m,
        Df_m=Df_m,
        beam_b_mm=beam_b,
        beam_h_mm=beam_h,
        p_base_std_kPa=p_std,
        R0_allow_kPa=R0_kPa,
        punch_force_kN=V_wing,
        punch_capacity_kN=Qb_wing,
        punch_ok=shear_wing_ok,
        rebar_x_diam_mm=dx,
        rebar_x_spacing_mm=sx,
        rebar_x_label=lbl_wing,
        rebar_y_diam_mm=10,
        rebar_y_spacing_mm=200,
        rebar_y_label="Ø10a200 (CT)",
        extra_beam_rebar=extra_lbl,
        overall_status="ĐẠT" if all_ok else "KHÔNG ĐẠT",
        note="; ".join(notes) if notes else "Thỏa mãn nền đất, cánh móng & dầm móng",
    )


def _pile_layout(n_piles: int, d_m: float) -> Tuple[float, float, List[Tuple[float, float]]]:
    """Tạo tọa độ cọc (x_i, y_i) và kích thước đài (L, B) theo quy chuẩn khoảng cách cọc 3d, mép đài 1d (>=0.25m)."""
    s = 3.0 * d_m
    edge = max(0.25, 1.0 * d_m)

    if n_piles <= 2:
        coords = [(-s / 2.0, 0.0), (s / 2.0, 0.0)]
        L = _round_up_step(s + 2.0 * edge, 0.1)
        B = _round_up_step(d_m + 2.0 * edge, 0.1)
    elif n_piles == 3:
        h_tri = s * math.sqrt(3.0) / 2.0
        coords = [(-s / 2.0, -h_tri / 3.0), (s / 2.0, -h_tri / 3.0), (0.0, 2.0 * h_tri / 3.0)]
        L = _round_up_step(s + 2.0 * edge, 0.1)
        B = _round_up_step(h_tri + d_m + 2.0 * edge, 0.1)
    elif n_piles == 4:
        coords = [(-s / 2.0, -s / 2.0), (s / 2.0, -s / 2.0), (-s / 2.0, s / 2.0), (s / 2.0, s / 2.0)]
        L = _round_up_step(s + 2.0 * edge, 0.1)
        B = L
    elif n_piles == 5:
        off = s / math.sqrt(2.0)
        coords = [(0.0, 0.0), (-off, -off), (off, -off), (-off, off), (off, off)]
        L = _round_up_step(2.0 * off + 2.0 * edge, 0.1)
        B = L
    else:  # 6 cọc (2 hàng x 3 cột)
        coords = [
            (-s, -s / 2.0),
            (0.0, -s / 2.0),
            (s, -s / 2.0),
            (-s, s / 2.0),
            (0.0, s / 2.0),
            (s, s / 2.0),
        ]
        L = _round_up_step(2.0 * s + 2.0 * edge, 0.1)
        B = _round_up_step(s + 2.0 * edge, 0.1)

    return L, B, coords


def design_pile_cap(
    foundation_id: str,
    axis_id: str,
    N_std_kN: float,
    N_design_kN: float,
    M_design_kNm: float,
    col_b_mm: int,
    col_h_mm: int,
    pile_section_mm: int,
    pile_capacity_kN: float,
    Df_m: float,
    concrete_grade: str,
    rebar_grade: str,
    pile_length_m: float = 12.0,
) -> FoundationDesignResult:
    """Thiết kế Đài cọc ép BTCT theo TCVN 10304:2025 & TCVN 5574:2018."""
    conc = get_concrete(concrete_grade)
    rebar = get_rebar(rebar_grade)
    alpha_r = calc_alpha_R(rebar.name)
    cover = 70  # Lớp bảo vệ đáy đài cọc (kể đầu cọc ngàm 100mm -> trọng tâm cốt thép ~120mm)

    d_m = pile_section_mm / 1000.0
    # 1. Chọn số lượng cọc (kể trọng lượng đài & đất phủ ~ 1.15 lần tải chân cột)
    n_piles = max(2, int(math.ceil((1.15 * N_design_kN) / max(pile_capacity_kN, 50.0))))
    n_piles = min(n_piles, 6)

    # Kiểm tra phản lực đầu cọc cực đại, tự tăng số cọc nếu vượt P_tk
    for _ in range(5):
        L_m, B_m, coords = _pile_layout(n_piles, d_m)
        H_m = 0.7 if n_piles <= 3 else (0.8 if n_piles <= 5 else 0.9)
        G_cap_kN = 1.1 * (L_m * B_m * Df_m * 20.0)
        sum_x2 = sum(x ** 2 for x, _ in coords)
        x_max = max(abs(x) for x, _ in coords) if coords else 0.0
        p_max = (N_design_kN + G_cap_kN) / n_piles + (abs(M_design_kNm) * x_max / sum_x2 if sum_x2 > 1e-6 else 0.0)
        if p_max <= pile_capacity_kN or n_piles >= 6:
            break
        n_piles += 1

    p_max = round(p_max, 1)
    pile_ok = p_max <= 1.1 * pile_capacity_kN  # Cho phép hệ số góc có gió/mô men

    # 2. Kiểm tra chọc thủng cột qua đài cọc (TCVN 5574:2018 / TCVN 10304:2025)
    punch_ok = False
    punch_force = 0.0
    punch_cap = 0.0
    h_c_m = col_h_mm / 1000.0
    b_c_m = col_b_mm / 1000.0

    for _ in range(8):
        h0_mm = H_m * 1000.0 - 120.0  # Ngàm đầu cọc 100mm + lớp thép đáy
        h0_m = h0_mm / 1000.0

        # Các cọc nằm ngoài hình tháp chọc thủng 45 độ tính từ mép cột
        outer_piles = [
            (px, py)
            for px, py in coords
            if abs(px) > (h_c_m / 2.0 + h0_m) or abs(py) > (b_c_m / 2.0 + h0_m)
        ]
        punch_force = round(len(outer_piles) * p_max, 1)
        u_tb_mm = 2.0 * (col_b_mm + col_h_mm + 2.0 * h0_mm)
        # Đài cọc có tỷ lệ c/h0 nhỏ làm tăng kháng chọc thủng (lấy hệ số an toàn tối thiểu 1.0)
        punch_cap = round((conc.Rbt * u_tb_mm * h0_mm) / 1000.0, 1)

        if punch_force <= punch_cap:
            punch_ok = True
            break
        H_m = round(H_m + 0.1, 2)

    # 3. Tính thép chịu uốn đáy đài cọc 2 phương (mô men của các cọc nằm ngoài mép cột)
    h0_mm = H_m * 1000.0 - 120.0
    M_x_total = sum(p_max * max(0.0, abs(px) - h_c_m / 2.0) for px, _ in coords if px > 0)
    M_y_total = sum(p_max * max(0.0, abs(py) - b_c_m / 2.0) for _, py in coords if py > 0)

    M_x_1m = M_x_total / max(B_m, 0.5)
    M_y_1m = M_y_total / max(L_m, 0.5)

    dx, sx, lbl_x, ok_x = _select_footing_rebar_1m(M_x_1m, h0_mm, conc.Rb, rebar.Rs, alpha_r, min_diam=14)
    dy, sy, lbl_y, ok_y = _select_footing_rebar_1m(M_y_1m, h0_mm - 16.0, conc.Rb, rebar.Rs, alpha_r, min_diam=14)

    # 4. Tính RỌ THÉP MÓNG CỌC (Lưới thép lớp trên + Đai vòng mặt bên + Râu đầu cọc + Chân chó kê)
    H_mm = int(round(H_m * 1000.0))
    G_cap_kN_final = 1.1 * (L_m * B_m * Df_m * 20.0)
    sum_x2_f = sum(x ** 2 for x, _ in coords)
    x_max_f = max(abs(x) for x, _ in coords) if coords else 0.0
    p_min = (N_design_kN + G_cap_kN_final) / n_piles - (abs(M_design_kNm) * x_max_f / sum_x2_f if sum_x2_f > 1e-6 else 0.0)
    M_top_neg_1m = 0.0
    if p_min < 0.0:
        # Cọc chịu nhổ gây mô-men âm căng thớ trên đài cọc
        M_top_neg_1m = round(abs(p_min) * max(0.15, x_max_f - h_c_m / 2.0) / max(B_m, 0.5), 2)

    if M_top_neg_1m > 1.0:
        dtx, stx, lbl_tx, ok_tx = _select_footing_rebar_1m(M_top_neg_1m, max(200.0, H_mm - 65.0), conc.Rb, rebar.Rs, alpha_r, min_diam=12)
        dty, sty, lbl_ty, ok_ty = _select_footing_rebar_1m(M_top_neg_1m * 0.7, max(200.0, H_mm - 80.0), conc.Rb, rebar.Rs, alpha_r, min_diam=12)
    else:
        # Lưới cấu tạo lớp trên tạo rọ hộp chống co ngót nhiệt & ổn định đầu cọc (TCVN 5574:2018)
        if H_mm <= 700:
            dtx, stx, dty, sty = 10, 200, 10, 200
        elif H_mm <= 800:
            dtx, stx, dty, sty = 12, 200, 12, 200
        else:
            dtx, stx, dty, sty = 12, 150, 12, 150
        lbl_tx, lbl_ty = f"Ø{dtx}a{stx}", f"Ø{dty}a{sty}"
        ok_tx, ok_ty = True, True

    # Đai vòng mặt bên (đai hông chu vi đài chống nứt mặt bên & giữ khung rọ hộp)
    sh_d = 10 if H_mm <= 800 else 12
    sh_s = 200
    sh_layers = max(1, int(math.floor((H_mm - 200) / sh_s)))
    sh_lbl = f"{sh_layers} lớp Ø{sh_d}a{sh_s} (chu vi đài)"

    # Thép râu đầu cọc (đập đầu cọc ngàm 100mm vào đài, 4 thanh thép chủ cọc bẻ loe neo >= 35d)
    pd_d = 14 if pile_section_mm <= 200 else (16 if pile_section_mm <= 250 else 18)
    pd_cnt = 4
    pd_lan = max(500, 35 * pd_d)
    pd_lbl = f"{pd_cnt}Ø{pd_d}/cọc (ngàm 100 + neo {pd_lan}mm)"

    # Chân chó kê giữ khoảng cách giữa lưới dưới và lưới trên
    ch_d = 12 if H_mm <= 800 else 14
    ch_cnt = max(4, int(math.ceil(L_m * B_m * 1.5)))
    ch_lbl = f"{ch_cnt} cái Ø{ch_d}"

    all_ok = pile_ok and punch_ok and ok_x and ok_y and ok_tx and ok_ty
    notes = []
    if not pile_ok:
        notes.append(f"P_max ({p_max} kN) > P_tk ({pile_capacity_kN} kN): cần tăng sức chịu tải cọc hoặc số cọc")
    if not punch_ok:
        notes.append("Không đạt chọc thủng đài — tăng chiều cao đài H")
    if not (ok_x and ok_y and ok_tx and ok_ty):
        notes.append("Thép chịu uốn đài vượt giới hạn — tăng H đài")
    if M_top_neg_1m > 1.0:
        notes.append(f"Có lực nhổ cọc (M⁻ trên = {M_top_neg_1m} kNm/m) — đã tính chịu lực cho lưới lớp trên")

    return FoundationDesignResult(
        foundation_id=foundation_id,
        axis_id=axis_id,
        foundation_type="Móng cọc ép",
        N_std_kN=round(N_std_kN, 1),
        N_design_kN=round(N_design_kN, 1),
        M_design_kNm=round(M_design_kNm, 1),
        L_m=L_m,
        B_m=B_m,
        H_m=H_m,
        Df_m=Df_m,
        pile_count=n_piles,
        pile_section_mm=pile_section_mm,
        pile_length_m=pile_length_m,
        P_max_pile_kN=p_max,
        P_allow_pile_kN=pile_capacity_kN,
        punch_force_kN=punch_force,
        punch_capacity_kN=punch_cap,
        punch_ok=punch_ok,
        rebar_x_diam_mm=dx,
        rebar_x_spacing_mm=sx,
        rebar_x_label=lbl_x,
        rebar_y_diam_mm=dy,
        rebar_y_spacing_mm=sy,
        rebar_y_label=lbl_y,
        overall_status="ĐẠT" if all_ok else "KHÔNG ĐẠT",
        note="; ".join(notes) if notes else f"Đài {n_piles} cọc {pile_section_mm}×{pile_section_mm} (đủ rọ thép trên/dưới + đai hông) — ĐẠT",
        has_top_cage=True,
        M_top_neg_kNm_m=M_top_neg_1m,
        top_rebar_x_diam_mm=dtx,
        top_rebar_x_spacing_mm=stx,
        top_rebar_x_label=lbl_tx,
        top_rebar_y_diam_mm=dty,
        top_rebar_y_spacing_mm=sty,
        top_rebar_y_label=lbl_ty,
        side_hoop_diam_mm=sh_d,
        side_hoop_spacing_mm=sh_s,
        side_hoop_layers=sh_layers,
        side_hoop_label=sh_lbl,
        pile_dowel_diam_mm=pd_d,
        pile_dowel_count_per_pile=pd_cnt,
        pile_dowel_anchor_mm=pd_lan,
        pile_dowel_label=pd_lbl,
        chair_bar_diam_mm=ch_d,
        chair_bar_count=ch_cnt,
        chair_bar_label=ch_lbl,
    )


def ensure_pile_cap_cage_fields(fnd_rec: Dict[str, Any]) -> Dict[str, Any]:
    """Bổ sung tự động thông số rọ thép đài cọc cho dữ liệu dự án cũ chưa có trường lớp trên/đai hông."""
    if fnd_rec.get("foundation_type") != "Móng cọc ép" or fnd_rec.get("has_top_cage"):
        return fnd_rec
    H_mm = int(round(float(fnd_rec.get("H_m", 0.7) or 0.7) * 1000.0))
    L_m = float(fnd_rec.get("L_m", 1.4) or 1.4)
    B_m = float(fnd_rec.get("B_m", 1.2) or 1.2)
    p_sec = int(fnd_rec.get("pile_section_mm", 250) or 250)

    dt, st = (10, 200) if H_mm <= 700 else ((12, 200) if H_mm <= 800 else (12, 150))
    sh_d = 10 if H_mm <= 800 else 12
    sh_layers = max(1, int(math.floor((H_mm - 200) / 200)))
    pd_d = 14 if p_sec <= 200 else (16 if p_sec <= 250 else 18)
    pd_lan = max(500, 35 * pd_d)
    ch_d = 12 if H_mm <= 800 else 14
    ch_cnt = max(4, int(math.ceil(L_m * B_m * 1.5)))

    fnd_rec.update(
        {
            "has_top_cage": True,
            "M_top_neg_kNm_m": float(fnd_rec.get("M_top_neg_kNm_m", 0.0)),
            "top_rebar_x_diam_mm": dt,
            "top_rebar_x_spacing_mm": st,
            "top_rebar_x_label": f"Ø{dt}a{st}",
            "top_rebar_y_diam_mm": dt,
            "top_rebar_y_spacing_mm": st,
            "top_rebar_y_label": f"Ø{dt}a{st}",
            "side_hoop_diam_mm": sh_d,
            "side_hoop_spacing_mm": 200,
            "side_hoop_layers": sh_layers,
            "side_hoop_label": f"{sh_layers} lớp Ø{sh_d}a200 (chu vi đài)",
            "pile_dowel_diam_mm": pd_d,
            "pile_dowel_count_per_pile": 4,
            "pile_dowel_anchor_mm": pd_lan,
            "pile_dowel_label": f"4Ø{pd_d}/cọc (ngàm 100 + neo {pd_lan}mm)",
            "chair_bar_diam_mm": ch_d,
            "chair_bar_count": ch_cnt,
            "chair_bar_label": f"{ch_cnt} cái Ø{ch_d}",
        }
    )
    return fnd_rec