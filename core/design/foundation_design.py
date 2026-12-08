"""Thiết kế Móng đơn, Móng băng (TCVN 9362:2012) và Đài cọc ép (TCVN 10304:2025 & TCVN 5574:2018) — Hỗ trợ lệch tâm 2 phương N, Mx, My."""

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
    # Mở rộng lệch tâm 2 phương (N, Mx, My) — mặc định 0.0 để tương thích ngược 100%
    Mx_design_kNm: float = 0.0
    My_design_kNm: float = 0.0
    Mx_std_kNm: float = 0.0
    My_std_kNm: float = 0.0
    p_base_min_kPa: float = 0.0
    P_min_pile_kN: float = 0.0
    # Mở rộng kiểm tra móng cọc nâng cao (TCVN 10304:2025): hiệu ứng nhóm, cọc chịu kéo/nhổ & tải ngang
    pile_group_efficiency: float = 1.0
    P_allow_pile_group_kN: float = 0.0
    pile_group_ok: bool = True
    P_uplift_max_kN: float = 0.0
    P_uplift_allow_kN: float = 0.0
    uplift_ok: bool = True
    H_design_kN: float = 0.0
    H_pile_max_kN: float = 0.0
    H_pile_allow_kN: float = 0.0
    lateral_ok: bool = True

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
    as_min = 0.001 * b_mm * h0_mm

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
    Mx_design_kNm: float | None = None,
    My_design_kNm: float = 0.0,
    Mx_std_kNm: float | None = None,
    My_std_kNm: float | None = None,
) -> FoundationDesignResult:
    """Thiết kế Móng đơn BTCT chịu nén lệch tâm 1 phương hoặc 2 phương đồng thời (N, Mx, My) theo TCVN 9362:2012 & TCVN 5574:2018."""
    conc = get_concrete(concrete_grade)
    rebar = get_rebar(rebar_grade)
    alpha_r = calc_alpha_R(rebar.name)
    cover = MIN_CONCRETE_COVER_MM["foundation_with_lean"]

    mx_des = abs(float(Mx_design_kNm)) if Mx_design_kNm is not None else abs(float(M_design_kNm))
    my_des = abs(float(My_design_kNm))
    mx_std = abs(float(Mx_std_kNm)) if Mx_std_kNm is not None else (mx_des / 1.15)
    my_std = abs(float(My_std_kNm)) if My_std_kNm is not None else (my_des / 1.15)
    is_biaxial = (mx_std > 1e-3) and (my_std > 1e-3)
    allow_corner_kPa = round((1.5 if is_biaxial else 1.2) * R0_kPa, 1)

    # 1. Xác định sơ bộ diện tích đáy móng (kể hệ số lệch tâm ~1.15..1.25)
    net_allow_kPa = max(25.0, R0_kPa - gamma_tb_kN_m3 * Df_m)
    ecc_boost = 1.25 if is_biaxial else 1.15
    a_req_m2 = (ecc_boost * N_std_kN) / net_allow_kPa

    ratio = max(1.0, min(1.5, col_h_mm / max(col_b_mm, 100)))
    B_m = max(1.0, _round_up_step(math.sqrt(a_req_m2 / ratio), 0.1))
    L_m = max(1.0, _round_up_step(B_m * ratio, 0.1))

    # Kiểm tra & tăng kích thước theo TCVN 9362:2012 §4.6.9 (p_tb <= R0, p_cạnh <= 1.2*R0, p_góc <= 1.5*R0, p_min >= 0)
    for _ in range(25):
        A_m2 = L_m * B_m
        Wx_m3 = B_m * (L_m ** 2) / 6.0
        Wy_m3 = L_m * (B_m ** 2) / 6.0
        p_tb = N_std_kN / A_m2 + gamma_tb_kN_m3 * Df_m
        p_ex = p_tb + (mx_std / Wx_m3)
        p_ey = p_tb + (my_std / Wy_m3)
        p_max = p_tb + (mx_std / Wx_m3) + (my_std / Wy_m3)
        p_min = p_tb - (mx_std / Wx_m3) - (my_std / Wy_m3)
        if (
            p_tb <= R0_kPa
            and p_ex <= 1.2 * R0_kPa
            and p_ey <= 1.2 * R0_kPa
            and p_max <= allow_corner_kPa
            and p_min >= 0.0
        ):
            break
        if p_ey > p_ex:
            B_m = round(B_m + 0.1, 2)
        else:
            L_m = round(L_m + 0.1, 2)
            if L_m > 1.6 * B_m:
                B_m = round(B_m + 0.1, 2)

    A_m2 = L_m * B_m
    Wx_m3 = B_m * (L_m ** 2) / 6.0
    Wy_m3 = L_m * (B_m ** 2) / 6.0
    p_tb_std = round(N_std_kN / A_m2 + gamma_tb_kN_m3 * Df_m, 1)
    p_ex_std = p_tb_std + mx_std / Wx_m3
    p_ey_std = p_tb_std + my_std / Wy_m3
    p_max_std = round(p_tb_std + mx_std / Wx_m3 + my_std / Wy_m3, 1)
    p_min_std = round(p_tb_std - mx_std / Wx_m3 - my_std / Wy_m3, 1)
    soil_ok = (
        (p_tb_std <= R0_kPa)
        and (p_ex_std <= 1.2 * R0_kPa)
        and (p_ey_std <= 1.2 * R0_kPa)
        and (p_max_std <= allow_corner_kPa)
        and (p_min_std >= 0.0)
    )

    # 2. Chọn chiều cao móng H và kiểm tra chọc thủng (TCVN 5574:2018 Mục 8.1.5)
    p_net_tt_x = N_design_kN / A_m2 + mx_des / Wx_m3
    p_net_tt_y = N_design_kN / A_m2 + my_des / Wy_m3
    H_m = max(0.4, _round_up_step((max(L_m, B_m) - min(col_b_mm, col_h_mm) / 1000.0) / 4.0, 0.05))
    punch_ok = False
    punch_force = 0.0
    punch_cap = 0.0

    for _ in range(12):
        h0_mm = H_m * 1000.0 - cover - 15.0
        h0_m = h0_mm / 1000.0
        b_c = col_b_mm / 1000.0
        h_c = col_h_mm / 1000.0

        a_pyr = min(L_m, h_c + 2.0 * h0_m) * min(B_m, b_c + 2.0 * h0_m)
        punch_base = max(0.0, (N_design_kN / A_m2) * max(0.0, A_m2 - a_pyr))
        u_tb_mm = 2.0 * (col_b_mm + col_h_mm + 2.0 * h0_mm)
        punch_cap = round((conc.Rbt * u_tb_mm * h0_mm) / 1000.0, 1)

        # Kiểm tra chọc thủng có kể mô-men lệch tâm Mx, My (Mục 8.1.5.3, CT 144-147 TCVN 5574:2018)
        ax_mm = col_h_mm + h0_mm
        ay_mm = col_b_mm + h0_mm
        Wbx_mm2 = (ax_mm ** 2) / 3.0 + ax_mm * ay_mm
        Wby_mm2 = (ay_mm ** 2) / 3.0 + ax_mm * ay_mm
        Mbx_u_kNm = (conc.Rbt * Wbx_mm2 * h0_mm) / 1e6
        Mby_u_kNm = (conc.Rbt * Wby_mm2 * h0_mm) / 1e6
        f_ratio = punch_base / max(punch_cap, 1e-6)
        m_ratio_raw = (0.5 * mx_des) / max(Mbx_u_kNm, 1e-6) + (0.5 * my_des) / max(Mby_u_kNm, 1e-6)
        m_ratio_eff = min(0.5 * f_ratio, m_ratio_raw)
        punch_force = round(punch_base + m_ratio_eff * punch_cap, 1)

        if punch_force <= punch_cap:
            punch_ok = True
            break
        H_m = round(H_m + 0.05, 2)

    # 3. Tính thép chịu uốn 2 phương tại mép cột (kể đủ áp lực lệch tâm theo cả X và Y)
    h0_x_mm = H_m * 1000.0 - cover - 8.0
    h0_y_mm = H_m * 1000.0 - cover - 22.0
    l_cant_x = max(0.0, (L_m - col_h_mm / 1000.0) / 2.0)
    l_cant_y = max(0.0, (B_m - col_b_mm / 1000.0) / 2.0)

    M_x = 0.5 * p_net_tt_x * (l_cant_x ** 2)
    M_y = 0.5 * p_net_tt_y * (l_cant_y ** 2)

    dx, sx, lbl_x, ok_x = _select_footing_rebar_1m(M_x, h0_x_mm, conc.Rb, rebar.Rs, alpha_r, min_diam=12)
    dy, sy, lbl_y, ok_y = _select_footing_rebar_1m(M_y, h0_y_mm, conc.Rb, rebar.Rs, alpha_r, min_diam=12)

    notes = []
    if is_biaxial:
        notes.append(f"Lệch tâm 2P (Mx={mx_des:.1f}, My={my_des:.1f} kNm; p_min={p_min_std:.1f} kPa)")
    if p_min_std < 0.0:
        notes.append(f"Tách đáy móng (p_min={p_min_std} < 0) — cần tăng kích thước hoặc đổi Móng băng/Cọc")
    elif not soil_ok:
        notes.append(f"Áp lực đất p_max={p_max_std} kPa vượt giới hạn ({allow_corner_kPa} kPa) — nên đổi sang Móng băng/Cọc ép")
    if not punch_ok:
        notes.append("Không đạt chọc thủng — cần tăng chiều cao móng H")
    if not (ok_x and ok_y):
        notes.append("Thép chịu uốn vượt giới hạn — tăng H móng")

    status = "ĐẠT" if (soil_ok and punch_ok and ok_x and ok_y) else "KHÔNG ĐẠT"
    m_res_disp = round(math.hypot(mx_des, my_des) if is_biaxial else mx_des, 1)
    return FoundationDesignResult(
        foundation_id=foundation_id,
        axis_id=axis_id,
        foundation_type="Móng đơn",
        N_std_kN=round(N_std_kN, 1),
        N_design_kN=round(N_design_kN, 1),
        M_design_kNm=m_res_disp,
        L_m=L_m,
        B_m=B_m,
        H_m=H_m,
        Df_m=Df_m,
        p_base_std_kPa=p_max_std,
        R0_allow_kPa=allow_corner_kPa,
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
        Mx_design_kNm=round(mx_des, 1),
        My_design_kNm=round(my_des, 1),
        Mx_std_kNm=round(mx_std, 1),
        My_std_kNm=round(my_std, 1),
        p_base_min_kPa=p_min_std,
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

    L_strip = max(total_length_m + 1.0, 2.0)
    q_std_kN_m = total_N_std_kN / L_strip
    q_des_kN_m = total_N_design_kN / L_strip

    net_allow = max(25.0, R0_kPa - gamma_tb_kN_m3 * Df_m)
    B_m = max(1.0, _round_up_step((1.05 * q_std_kN_m) / net_allow, 0.1))
    for _ in range(15):
        p_std = round(q_std_kN_m / B_m + gamma_tb_kN_m3 * Df_m, 1)
        if p_std <= R0_kPa + 1e-4:
            break
        B_m = round(B_m + 0.1, 2)
    p_std = round(q_std_kN_m / B_m + gamma_tb_kN_m3 * Df_m, 1)
    soil_ok = p_std <= R0_kPa + 1e-4

    beam_b = 300
    beam_h = max(600, int(_round_up_step(avg_span_m / 6.0, 0.1) * 1000))
    H_wing_m = max(0.30, _round_up_step((B_m - beam_b / 1000.0) / 5.0, 0.05))

    l_wing = max(0.0, (B_m - beam_b / 1000.0) / 2.0)
    p_net_tt = q_des_kN_m / B_m
    M_wing = 0.5 * p_net_tt * (l_wing ** 2)
    V_wing = round(p_net_tt * l_wing, 1)
    for _ in range(10):
        h0_wing = H_wing_m * 1000.0 - cover - 8.0
        dx, sx, lbl_wing, ok_wing = _select_footing_rebar_1m(
            M_wing, h0_wing, conc.Rb, rebar.Rs, alpha_r, min_diam=12
        )
        Qb_wing = round((0.5 * conc.Rbt * 1000.0 * h0_wing) / 1000.0, 1)
        shear_wing_ok = V_wing <= Qb_wing + 1e-4
        if ok_wing and shear_wing_ok:
            break
        H_wing_m = round(H_wing_m + 0.05, 2)

    M_beam_sup = round(q_des_kN_m * (avg_span_m ** 2) / 10.0, 1)
    M_beam_mid = round(q_des_kN_m * (avg_span_m ** 2) / 12.0, 1)
    V_beam = round(0.55 * q_des_kN_m * avg_span_m, 1)

    # Phản lực đất đẩy ngược từ dưới lên: gối cột căng thớ DƯỚI (qL²/10), giữa nhịp căng thớ TRÊN (qL²/12)
    beam_res = design_beam(
        beam_id=f"DM-{axis_id}",
        story_name="Móng",
        span_m=avg_span_m,
        b_mm=beam_b,
        h_mm=beam_h,
        M_left_neg_kNm=M_beam_mid,
        M_mid_pos_kNm=M_beam_sup,
        M_right_neg_kNm=M_beam_mid,
        V_max_kN=V_beam,
        concrete_grade=concrete_grade,
        main_rebar_grade=rebar_grade,
        stirrup_rebar_grade=stirrup_grade,
    )

    extra_lbl = (
        f"Dầm {beam_b}×{beam_h}: Trên (nhịp) {beam_res.top_left.rebar_label} / "
        f"Dưới (gối cột) {beam_res.bot_mid.rebar_label} | Đai {beam_res.shear.label}"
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
        p_base_min_kPa=p_std,
    )


def _pile_layout(n_piles: int, d_m: float) -> Tuple[float, float, List[Tuple[float, float]]]:
    """Tạo tọa độ cọc (x_i, y_i) và kích thước đài (L, B) cho đài 2 đến 9 cọc (khoảng cách cọc >= 3d, mép đài >= max(1d, 0.25m))."""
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
    elif n_piles == 6:
        coords = [
            (-s, -s / 2.0), (0.0, -s / 2.0), (s, -s / 2.0),
            (-s, s / 2.0), (0.0, s / 2.0), (s, s / 2.0),
        ]
        L = _round_up_step(2.0 * s + 2.0 * edge, 0.1)
        B = _round_up_step(s + 2.0 * edge, 0.1)
    elif n_piles == 7:
        # 2 - 3 - 2 đối xứng 2 trục (khoảng cách tối thiểu >= 3d)
        coords = [
            (-s / 2.0, -s), (s / 2.0, -s),
            (-s, 0.0), (0.0, 0.0), (s, 0.0),
            (-s / 2.0, s), (s / 2.0, s),
        ]
        L = _round_up_step(2.0 * s + 2.0 * edge, 0.1)
        B = L
    elif n_piles == 8:
        # Vành 3x3 khuyết tâm (8 cọc chu vi)
        coords = [
            (-s, -s), (0.0, -s), (s, -s),
            (-s, 0.0), (s, 0.0),
            (-s, s), (0.0, s), (s, s),
        ]
        L = _round_up_step(2.0 * s + 2.0 * edge, 0.1)
        B = L
    else:  # 9 cọc (lưới 3x3)
        coords = [
            (ix * s, iy * s)
            for iy in (-1, 0, 1)
            for ix in (-1, 0, 1)
        ]
        L = _round_up_step(2.0 * s + 2.0 * edge, 0.1)
        B = L

    return L, B, coords


def _calc_pile_group_efficiency(n_piles: int, spacing_ratio: float = 3.0) -> float:
    """Hệ số hiệu ứng nhóm cọc ép (TCVN 10304:2025 — quy đổi Converse-Labarre cho phần ma sát thành + sức kháng mũi)."""
    n = max(1, int(n_piles))
    if n <= 1:
        return 1.0
    grid_dims = {
        2: (2, 1),
        3: (2, 2),
        4: (2, 2),
        5: (3, 2),
        6: (3, 2),
        7: (3, 3),
        8: (3, 3),
        9: (3, 3),
    }
    nx, ny = grid_dims.get(n, (3, 3))
    s_over_d = max(2.0, float(spacing_ratio))
    theta_deg = math.degrees(math.atan(1.0 / s_over_d))
    eta_cl = 1.0 - (theta_deg / 90.0) * (((nx - 1) * ny + (ny - 1) * nx) / float(nx * ny))
    # Cọc ép nhà phố làm việc kết hợp ma sát thành (~50%) và sức kháng mũi (~50%)
    eta_eff = 1.0 - 0.50 * (1.0 - eta_cl)
    return round(max(0.75, min(1.0, eta_eff)), 3)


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
    Mx_design_kNm: float | None = None,
    My_design_kNm: float = 0.0,
    gamma_tb_kN_m3: float = 20.0,
    N_min_design_kN: float | None = None,
    H_design_kN: float = 0.0,
    Hx_design_kN: float = 0.0,
    Hy_design_kN: float = 0.0,
    pile_uplift_capacity_kN: float | None = None,
    pile_lateral_capacity_kN: float | None = None,
    auto_size_uplift_lateral: bool = False,
) -> FoundationDesignResult:
    """Thiết kế Đài cọc ép BTCT (2–9 cọc) chịu lệch tâm 1 phương hoặc 2 phương đồng thời (N, Mx, My) theo TCVN 10304:2025 & TCVN 5574:2018."""
    conc = get_concrete(concrete_grade)
    rebar = get_rebar(rebar_grade)
    alpha_r = calc_alpha_R(rebar.name)

    mx_des = abs(float(Mx_design_kNm)) if Mx_design_kNm is not None else abs(float(M_design_kNm))
    my_des = abs(float(My_design_kNm))
    is_biaxial = (mx_des > 1e-3) and (my_des > 1e-3)

    d_m = pile_section_mm / 1000.0
    max_piles = 9
    # 1. Chọn số lượng cọc (kể trọng lượng đài & đất phủ ~ 1.15 lần tải chân cột)
    n_piles = max(2, int(math.ceil((1.15 * N_design_kN) / max(pile_capacity_kN, 50.0))))
    n_piles = min(n_piles, max_piles)

    p_max = 0.0
    p_min = 0.0
    L_m, B_m, H_m = 1.4, 0.8, 0.7
    coords: List[Tuple[float, float]] = []

    # Kiểm tra phản lực đầu cọc cực đại 2 phương, tự tăng số cọc (tối đa 9 cọc) nếu vượt P_tk
    for _ in range(max_piles):
        L_m, B_m, coords = _pile_layout(n_piles, d_m)
        H_m = 0.7 if n_piles <= 3 else (0.8 if n_piles <= 5 else (0.9 if n_piles <= 6 else 1.0))
        G_cap_kN = 1.1 * (L_m * B_m * Df_m * gamma_tb_kN_m3)
        sum_x2 = sum(x ** 2 for x, _ in coords)
        sum_y2 = sum(y ** 2 for _, y in coords)
        p_avg = (N_design_kN + G_cap_kN) / n_piles
        n_min_u = float(N_min_design_kN) if N_min_design_kN is not None else N_design_kN
        p_avg_min = (min(N_design_kN, n_min_u) + 0.9 * (L_m * B_m * Df_m * gamma_tb_kN_m3)) / n_piles
        p_max_list = []
        p_min_list = []
        for px, py in coords:
            dx_p = (mx_des * abs(px) / sum_x2) if sum_x2 > 1e-6 else 0.0
            dy_p = (my_des * abs(py) / sum_y2) if sum_y2 > 1e-6 else 0.0
            p_max_list.append(p_avg + dx_p + dy_p)
            p_min_list.append(p_avg_min - dx_p - dy_p)
        p_max = max(p_max_list) if p_max_list else p_avg
        p_min = min(p_min_list) if p_min_list else p_avg
        has_moment_cap = (mx_des > 1e-3) or (my_des > 1e-3)
        eta_g_try = _calc_pile_group_efficiency(n_piles, spacing_ratio=3.0)
        p_allow_g_try = pile_capacity_kN * eta_g_try
        p_max_size_lim = (1.2 * p_allow_g_try) if has_moment_cap else p_allow_g_try
        t_max_try = max(0.0, -p_min)
        uplift_ok_try = True
        if auto_size_uplift_lateral and pile_uplift_capacity_kN is not None and t_max_try > 1e-3:
            p_up_lim_try = 0.9 * max(20.0, float(pile_uplift_capacity_kN))
            uplift_ok_try = (t_max_try <= (p_up_lim_try / 1.15))
        h_res_try = (
            math.hypot(float(Hx_design_kN), float(Hy_design_kN))
            if (abs(float(Hx_design_kN)) > 1e-6 or abs(float(Hy_design_kN)) > 1e-6)
            else abs(float(H_design_kN))
        )
        lat_ok_try = True
        if auto_size_uplift_lateral and pile_lateral_capacity_kN is not None and h_res_try > 1e-3:
            lat_ok_try = ((h_res_try / max(n_piles, 1)) <= max(10.0, float(pile_lateral_capacity_kN)))
        if (
            p_avg <= p_allow_g_try
            and p_max <= p_max_size_lim
            and uplift_ok_try
            and lat_ok_try
        ) or n_piles >= max_piles:
            break
        n_piles += 1

    p_avg_final_chk = (N_design_kN + 1.1 * (L_m * B_m * Df_m * gamma_tb_kN_m3)) / max(n_piles, 1)
    p_max = round(p_max, 1)
    p_min = round(p_min, 1)
    has_moment_cap = (mx_des > 1e-3) or (my_des > 1e-3)
    pile_ok = (p_avg_final_chk <= pile_capacity_kN) and (
        p_max <= (1.2 * pile_capacity_kN if has_moment_cap else pile_capacity_kN)
    )

    # 2. Kiểm tra chọc thủng tháp nghiêng & cắt 1 phương qua đài cọc (TCVN 10304:2025 & TCVN 5574:2018)
    punch_ok = False
    punch_force = 0.0
    punch_cap = 0.0
    h_c_m = col_h_mm / 1000.0
    b_c_m = col_b_mm / 1000.0
    sum_x2_chk = sum(x ** 2 for x, _ in coords)
    sum_y2_chk = sum(y ** 2 for _, y in coords)

    for _ in range(10):
        h0_mm = H_m * 1000.0 - 120.0
        h0_m = h0_mm / 1000.0

        outer_piles = [
            (px, py)
            for px, py in coords
            if abs(px) > (h_c_m / 2.0 + 1e-6) or abs(py) > (b_c_m / 2.0 + 1e-6)
        ]
        f_punch_kN = round(N_design_kN * (len(outer_piles) / max(n_piles, 1)), 1)

        cx_vals = [max(0.0, abs(px) - d_m / 2.0 - h_c_m / 2.0) for px, _ in outer_piles if abs(px) > h_c_m / 2.0 + 1e-6]
        cy_vals = [max(0.0, abs(py) - d_m / 2.0 - b_c_m / 2.0) for _, py in outer_piles if abs(py) > b_c_m / 2.0 + 1e-6]

        if cx_vals and not cy_vals:
            cx_eff = max(0.4 * h0_m, min(1.0 * h0_m, min(cx_vals)))
            beta_x = h0_m / cx_eff
            cap_punch_kN = round((2.0 * beta_x * conc.Rbt * (B_m * 1000.0) * h0_mm) / 1000.0, 1)
        else:
            cx_eff = max(0.4 * h0_m, min(1.0 * h0_m, min(cx_vals))) if cx_vals else h0_m
            cy_eff = max(0.4 * h0_m, min(1.0 * h0_m, min(cy_vals))) if cy_vals else h0_m
            beta_x = h0_m / cx_eff
            beta_y = h0_m / cy_eff
            btb_x_mm = min(B_m, b_c_m + cy_eff) * 1000.0
            btb_y_mm = min(L_m, h_c_m + cx_eff) * 1000.0
            cap_punch_kN = round(
                (2.0 * beta_x * conc.Rbt * btb_x_mm * h0_mm + 2.0 * beta_y * conc.Rbt * btb_y_mm * h0_mm) / 1000.0,
                1,
            )

        ratios_chk = [(f_punch_kN / max(cap_punch_kN, 1e-6), f_punch_kN, cap_punch_kN)]
        # Kiểm tra cắt 1 phương ở cả 2 phía (+/-) của mỗi trục để bao trọn đài bất đối xứng (như đài 3 cọc)
        for sign in (1.0, -1.0):
            side_x = [(px, py) for px, py in coords if sign * px > h_c_m / 2.0 + 1e-6]
            if side_x:
                q_1x_s = sum(
                    p_avg_final_chk
                    + ((mx_des * abs(px) / sum_x2_chk) if sum_x2_chk > 1e-6 else 0.0)
                    + ((my_des * abs(py) / sum_y2_chk) if sum_y2_chk > 1e-6 else 0.0)
                    for px, py in side_x
                )
                cx_side = [max(0.0, abs(px) - d_m / 2.0 - h_c_m / 2.0) for px, _ in side_x]
                c1x_s = max(0.3 * h0_m, min(3.0 * h0_m, min(cx_side)))
                qb_1x_s = round(min(2.5, max(0.5, 1.5 * h0_m / c1x_s)) * conc.Rbt * (B_m * 1000.0) * h0_mm / 1000.0, 1)
                if q_1x_s > 0.0:
                    ratios_chk.append((q_1x_s / max(qb_1x_s, 1e-6), round(q_1x_s, 1), qb_1x_s))

            side_y = [(px, py) for px, py in coords if sign * py > b_c_m / 2.0 + 1e-6]
            if side_y:
                q_1y_s = sum(
                    p_avg_final_chk
                    + ((mx_des * abs(px) / sum_x2_chk) if sum_x2_chk > 1e-6 else 0.0)
                    + ((my_des * abs(py) / sum_y2_chk) if sum_y2_chk > 1e-6 else 0.0)
                    for px, py in side_y
                )
                cy_side = [max(0.0, abs(py) - d_m / 2.0 - b_c_m / 2.0) for _, py in side_y]
                c1y_s = max(0.3 * h0_m, min(3.0 * h0_m, min(cy_side)))
                qb_1y_s = round(min(2.5, max(0.5, 1.5 * h0_m / c1y_s)) * conc.Rbt * (L_m * 1000.0) * h0_mm / 1000.0, 1)
                if q_1y_s > 0.0:
                    ratios_chk.append((q_1y_s / max(qb_1y_s, 1e-6), round(q_1y_s, 1), qb_1y_s))
        worst_r, punch_force, punch_cap = max(ratios_chk, key=lambda t: t[0])

        if worst_r <= 1.0:
            punch_ok = True
            break
        H_m = round(H_m + 0.1, 2)

    # 3. Tính thép chịu uốn đáy đài cọc 2 phương theo phản lực ròng từ tải chân cột
    # (trọng lượng bản thân đài & đất phủ truyền thẳng xuống cọc, không gây uốn bản đài)
    h0_mm = H_m * 1000.0 - 120.0
    sum_x2_f = sum(x ** 2 for x, _ in coords)
    sum_y2_f = sum(y ** 2 for _, y in coords)
    p_avg_f = N_design_kN / max(n_piles, 1)

    M_x_pos = 0.0
    M_x_neg = 0.0
    M_y_pos = 0.0
    M_y_neg = 0.0
    for px, py in coords:
        p_i_worst = (
            p_avg_f
            + ((mx_des * abs(px) / sum_x2_f) if sum_x2_f > 1e-6 else 0.0)
            + ((my_des * abs(py) / sum_y2_f) if sum_y2_f > 1e-6 else 0.0)
        )
        if px > 1e-6:
            M_x_pos += p_i_worst * max(0.0, px - h_c_m / 2.0)
        elif px < -1e-6:
            M_x_neg += p_i_worst * max(0.0, abs(px) - h_c_m / 2.0)
        if py > 1e-6:
            M_y_pos += p_i_worst * max(0.0, py - b_c_m / 2.0)
        elif py < -1e-6:
            M_y_neg += p_i_worst * max(0.0, abs(py) - b_c_m / 2.0)
    M_x_total = max(M_x_pos, M_x_neg)
    M_y_total = max(M_y_pos, M_y_neg)

    M_x_1m = M_x_total / max(B_m, 0.5)
    M_y_1m = M_y_total / max(L_m, 0.5)

    dx, sx, lbl_x, ok_x = _select_footing_rebar_1m(M_x_1m, h0_mm, conc.Rb, rebar.Rs, alpha_r, min_diam=14)
    dy, sy, lbl_y, ok_y = _select_footing_rebar_1m(M_y_1m, h0_mm - 16.0, conc.Rb, rebar.Rs, alpha_r, min_diam=14)

    # 4. Tính RỌ THÉP MÓNG CỌC (Lưới thép lớp trên + Đai vòng mặt bên + Râu đầu cọc + Chân chó kê)
    H_mm = int(round(H_m * 1000.0))
    x_max_f = max((abs(x) for x, _ in coords), default=0.0)
    y_max_f = max((abs(y) for _, y in coords), default=0.0)
    M_top_neg_1m = 0.0
    if p_min < 0.0:
        m_top_x = abs(p_min) * max(0.15, x_max_f - h_c_m / 2.0) / max(B_m, 0.5)
        m_top_y = abs(p_min) * max(0.15, y_max_f - b_c_m / 2.0) / max(L_m, 0.5)
        M_top_neg_1m = round(max(m_top_x, m_top_y), 2)

    if M_top_neg_1m > 1.0:
        dtx, stx, lbl_tx, ok_tx = _select_footing_rebar_1m(M_top_neg_1m, max(200.0, H_mm - 65.0), conc.Rb, rebar.Rs, alpha_r, min_diam=12)
        dty, sty, lbl_ty, ok_ty = _select_footing_rebar_1m(M_top_neg_1m * 0.7, max(200.0, H_mm - 80.0), conc.Rb, rebar.Rs, alpha_r, min_diam=12)
    else:
        if H_mm <= 700:
            dtx, stx, dty, sty = 10, 200, 10, 200
        elif H_mm <= 800:
            dtx, stx, dty, sty = 12, 200, 12, 200
        else:
            dtx, stx, dty, sty = 12, 150, 12, 150
        lbl_tx, lbl_ty = f"Ø{dtx}a{stx}", f"Ø{dty}a{sty}"
        ok_tx, ok_ty = True, True

    sh_d = 10 if H_mm <= 800 else 12
    sh_s = 200
    sh_layers = max(1, int(math.floor((H_mm - 200) / sh_s)))
    sh_lbl = f"{sh_layers} lớp Ø{sh_d}a{sh_s} (chu vi đài)"

    pd_d = 14 if pile_section_mm <= 200 else (16 if pile_section_mm <= 250 else 18)
    pd_cnt = 4
    pd_lan = max(500, (40 if p_min < 0.0 else 35) * pd_d)
    pd_lbl = f"{pd_cnt}Ø{pd_d}/cọc (ngàm 100 + neo {pd_lan}mm)"

    ch_d = 12 if H_mm <= 800 else 14
    ch_cnt = max(4, int(math.ceil(L_m * B_m * 1.5)))
    ch_lbl = f"{ch_cnt} cái Ø{ch_d}"

    # 5. Kiểm tra nâng cao Móng cọc (TCVN 10304:2025): Hiệu ứng nhóm, Cọc chịu kéo/nhổ & Tải ngang chân cột
    eta_group = _calc_pile_group_efficiency(n_piles, spacing_ratio=3.0)
    p_allow_group = round(pile_capacity_kN * eta_group, 1)
    pile_group_ok = (p_avg_final_chk <= p_allow_group) and (
        p_max <= (1.2 * p_allow_group if has_moment_cap else p_allow_group)
    )

    # 5b. Cọc chịu kéo / nhổ (TCVN 10304:2025 §7.1.11)
    p_uplift_max = round(max(0.0, -p_min), 1)
    if pile_uplift_capacity_kN is not None and float(pile_uplift_capacity_kN) > 0.0:
        p_uplift_allow = round(float(pile_uplift_capacity_kN), 1)
    else:
        # Ước tính SCT kéo từ ma sát thành đất (~25% P_tk nén + 0.9*W_cọc) và bị chặn bởi thép râu cọc ngàm đài
        pile_self_wt_kN = (d_m ** 2) * max(4.0, float(pile_length_m)) * 25.0
        p_uplift_soil = 0.25 * pile_capacity_kN + 0.9 * pile_self_wt_kN
        as_dowel_mm2 = pd_cnt * (math.pi * (pd_d ** 2) / 4.0)
        p_uplift_mat = (as_dowel_mm2 * rebar.Rs) / 1000.0
        p_uplift_allow = round(min(p_uplift_soil, p_uplift_mat), 1)
    uplift_ok = p_uplift_max <= p_uplift_allow + 1e-6

    # 5c. Tải trọng ngang chân cột (TCVN 10304:2025 Phụ lục A)
    h_des_tot = round(max(abs(float(H_design_kN or 0.0)), math.hypot(abs(float(Hx_design_kN or 0.0)), abs(float(Hy_design_kN or 0.0)))), 1)
    h_pile_max = round(h_des_tot / max(n_piles, 1), 1)
    if pile_lateral_capacity_kN is not None and float(pile_lateral_capacity_kN) > 0.0:
        h_pile_allow = round(float(pile_lateral_capacity_kN), 1)
    else:
        # SCT ngang 1 cọc BTCT vuông ngàm cứng vào đài (giới hạn chuyển vị ngang <= 10mm & chịu cắt thân cọc)
        h_base_sec = 35.0 * ((pile_section_mm / 250.0) ** 2)
        h_pile_allow = round(min(h_base_sec, 0.12 * pile_capacity_kN) * max(0.80, eta_group), 1)
    lateral_ok = h_pile_max <= h_pile_allow + 1e-6

    all_ok = pile_ok and pile_group_ok and punch_ok and ok_x and ok_y and ok_tx and ok_ty and uplift_ok and lateral_ok
    notes = []
    if is_biaxial:
        if sum_y2_f <= 1e-6:
            notes.append(f"Đài 2 cọc: lệch tâm Mx={mx_des:.1f} kNm, My={my_des:.1f} kNm do hệ đà kiềng cân bằng")
        else:
            notes.append(f"Lệch tâm 2P (Mx={mx_des:.1f}, My={my_des:.1f} kNm; P_min={p_min:.1f} kN)")
    if not pile_ok:
        notes.append(f"P_max ({p_max} kN) > P_tk ({pile_capacity_kN} kN): cần tăng sức chịu tải cọc hoặc số cọc")
    if not pile_group_ok:
        notes.append(f"Cảnh báo hiệu ứng nhóm cọc (η_g={eta_group:.2f}, P_tk,nhóm={p_allow_group} kN): cân nhắc tăng bước cọc 3.5d hoặc thêm cọc")
    if not uplift_ok:
        notes.append(f"KHÔNG ĐẠT chịu kéo/nhổ cọc (T_max={p_uplift_max} > P_nhổ={p_uplift_allow} kN) — tăng chiều dài cọc, số cọc hoặc giằng đài")
    if not lateral_ok:
        notes.append(f"KHÔNG ĐẠT tải ngang đầu cọc (H_1c={h_pile_max} > H_tk={h_pile_allow} kN) — tăng tiết diện/số cọc hoặc hệ giằng móng")
    if not punch_ok:
        notes.append("Không đạt chọc thủng đài — tăng chiều cao đài H")
    if not (ok_x and ok_y and ok_tx and ok_ty):
        notes.append("Thép chịu uốn đài vượt giới hạn — tăng H đài")
    if M_top_neg_1m > 1.0:
        notes.append(f"Có lực nhổ cọc (T_max={p_uplift_max} kN, M⁻ trên = {M_top_neg_1m} kNm/m) — đã tính lưới trên & neo râu 40d")

    m_res_disp = round(math.hypot(mx_des, my_des) if is_biaxial else mx_des, 1)
    return FoundationDesignResult(
        foundation_id=foundation_id,
        axis_id=axis_id,
        foundation_type="Móng cọc ép",
        N_std_kN=round(N_std_kN, 1),
        N_design_kN=round(N_design_kN, 1),
        M_design_kNm=m_res_disp,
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
        Mx_design_kNm=round(mx_des, 1),
        My_design_kNm=round(my_des, 1),
        P_min_pile_kN=p_min,
        pile_group_efficiency=eta_group,
        P_allow_pile_group_kN=p_allow_group,
        pile_group_ok=pile_group_ok,
        P_uplift_max_kN=p_uplift_max,
        P_uplift_allow_kN=p_uplift_allow,
        uplift_ok=uplift_ok,
        H_design_kN=h_des_tot,
        H_pile_max_kN=h_pile_max,
        H_pile_allow_kN=h_pile_allow,
        lateral_ok=lateral_ok,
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
