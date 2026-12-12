"""Thiết kế Cầu thang bộ BTCT đa dạng hình học (5 dạng thang phổ biến nhà phố) theo TCVN 5574:2018 & TCVN 2737:2023."""

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict

from config.boq_norms import MIN_CONCRETE_COVER_MM
from config.load_standards import DEFLECTION_LIMITS, LIVE_LOAD_PRESETS
from config.materials import calc_alpha_R, get_concrete, get_rebar
from config.rebar_catalog import REBAR_CATALOG, get_slab_rebar_area_mm2_per_m
from core.design.beam_design import design_beam
from core.loads.dead_live_load import calc_wall_line_load

STAIR_TYPE_OPTIONS: Dict[str, str] = {
    "2_ve_chu_U": "Thang 2 vế chữ U (có chiếu nghỉ)",
    "1_ve_thang": "Thang 1 vế thẳng (chữ I — không DCN)",
    "2_ve_chu_L": "Thang 2 vế chữ L (vuông góc 90°)",
    "3_ve_chu_U": "Thang 3 vế chữ U (2 chiếu nghỉ phẳng — ôm thang máy)",
    "3_ve_chu_U_2cn_chia_bac": "Thang 3 vế chữ U — 2 chiếu nghỉ đều chia bậc",
    "3_ve_chu_U_1cn_chia_bac": "Thang 3 vế chữ U — 1 chiếu nghỉ chia bậc",
    "ban_gap_khuc": "Thang bản gấp khúc (Ziczac — 2 lớp thép)",
    "thang_tron": "Thang tròn / Thang cong không trụ (bản cong xoắn)",
    "thang_xoan_oc": "Thang xoắn ốc có trụ giữa (bậc console ngàm trụ)",
}


@dataclass
class StairDesignResult:
    stair_id: str
    story_name: str
    story_height_m: float
    total_steps: int
    step_rise_mm: float
    step_tread_mm: float
    ergonomic_2h_b_mm: float
    slope_deg: float
    flight_width_m: float
    flight_run_m: float
    landing_width_m: float
    calc_span_m: float
    waist_thickness_mm: int
    q_flight_design_kN_m2: float
    q_landing_design_kN_m2: float
    M_span_kNm_m: float
    M_sup_kNm_m: float
    main_bot_diam_mm: int
    main_bot_spacing_mm: int
    main_bot_label: str
    top_sup_diam_mm: int
    top_sup_spacing_mm: int
    top_sup_label: str
    dist_rebar_label: str
    est_deflection_mm: float
    allow_deflection_mm: float
    deflection_ok: bool
    # Dầm chiếu nghỉ
    landing_beam_size: str
    landing_beam_top: str
    landing_beam_bot: str
    landing_beam_stirrup: str
    landing_beam_status: str
    overall_status: str
    note: str = ""
    # Mở rộng đa dạng thang (có giá trị mặc định để tương thích 100% dữ liệu cũ)
    stair_type_code: str = "2_ve_chu_U"
    stair_type_name: str = "Thang 2 vế chữ U (có chiếu nghỉ)"
    num_flights: int = 2
    num_landings: int = 1
    has_landing_beam: bool = True
    flight1_steps: int = 10
    middle_flight_steps: int = 0
    step_detail_note: str = "Tách thép chịu kéo góc lõm, neo sâu ≥ 40d vào vùng nén."
    gamma_n: float = 1.0
    # Kiểm tra bề rộng vết nứt bản thang (TCVN 5574:2018 §8.2.2)
    M_crc_kNm_m: float = 0.0
    a_crc_long_mm: float = 0.0
    a_crc_short_mm: float = 0.0
    a_crc_allow_long_mm: float = 0.30
    a_crc_allow_short_mm: float = 0.40
    crack_ok: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _select_stair_rebar(
    moment_kNm_m: float, h0_mm: float, Rb_MPa: float, Rs_MPa: float, alpha_R: float
) -> tuple[int, int, str, bool]:
    b_mm = 1000.0
    as_min = 0.0015 * b_mm * h0_mm  # Bản thang tối thiểu 0.15%

    alpha_m = (moment_kNm_m * 1e6) / (Rb_MPa * b_mm * (h0_mm ** 2))
    if alpha_m > alpha_R:
        return 14, 100, "KHÔNG ĐẠT (Tăng dày bản thang)", False
    xi = 1.0 - math.sqrt(max(0.0, 1.0 - 2.0 * alpha_m))
    as_req = max((xi * Rb_MPa * b_mm * h0_mm) / Rs_MPa, as_min)

    candidates = []
    for d in [10, 12, 14]:
        for s in [200, 180, 150, 120, 100]:
            as_prov = get_slab_rebar_area_mm2_per_m(d, s)
            if as_prov >= as_req:
                w = REBAR_CATALOG[d].weight_kg_per_m * (1000.0 / s)
                candidates.append((w, d, s))

    if candidates:
        candidates.sort(key=lambda x: (x[0], x[1]))
        _, d_opt, s_opt = candidates[0]
        return d_opt, s_opt, f"Ø{d_opt}a{s_opt}", True
    return 14, 100, "Ø14a100 (Vượt giới hạn)", False


def design_staircase(
    stair_id: str,
    story_name: str,
    story_height_m: float,
    total_steps: int,
    step_tread_mm: float,
    flight_width_m: float,
    landing_width_m: float,
    stairwell_width_m: float,
    waist_thickness_mm: int,
    concrete_grade: str,
    slab_rebar_grade: str,
    main_rebar_grade: str,
    stirrup_rebar_grade: str,
    stair_type_code: str = "2_ve_chu_U",
    landing_beam_b_mm: int = 200,
    landing_beam_h_mm: int = 300,
    wall_on_landing_beam_mm: int = 100,
    flight1_steps: int = 0,
    middle_flight_steps: int = 3,
    gamma_n: float = 1.0,
    winder_landing_pos: str = "Dưới",
    winder_steps_per_landing: int = 2,
    has_landing_beam: bool | None = None,
) -> StairDesignResult:
    """
    Thiết kế tổng quát 5 dạng Cầu thang bộ BTCT (TCVN 5574:2018 & TCVN 2737:2023):
    - 2_ve_chu_U: Thang 2 vế chữ U có 1 chiếu nghỉ & 1 dầm chiếu nghỉ.
    - 1_ve_thang: Thang 1 vế thẳng chữ I (không có dầm chiếu nghỉ).
    - 2_ve_chu_L: Thang 2 vế chữ L vuông góc 90° (tính vế dài khống chế + chiếu nghỉ góc).
    - 3_ve_chu_U: Thang 3 vế chữ U có 2 chiếu nghỉ & 2 dầm chiếu nghỉ (ôm thang máy/giếng trời).
    - ban_gap_khuc: Thang bản gấp khúc ziczac 2 lớp thép (bê tông toàn khối, không xây bậc gạch).
    """
    stype = stair_type_code if stair_type_code in STAIR_TYPE_OPTIONS else "2_ve_chu_U"
    stype_name = STAIR_TYPE_OPTIONS[stype]

    conc = get_concrete(concrete_grade)
    r_slab = get_rebar(slab_rebar_grade)
    alpha_r = calc_alpha_R(r_slab.name)

    # 1. Hình học bậc thang & độ dốc
    n_tot = max(10, int(total_steps))
    step_rise_mm = round((story_height_m * 1000.0) / n_tot, 1)
    ergo = round(2.0 * step_rise_mm + step_tread_mm, 1)
    cos_a = step_tread_mm / math.hypot(step_rise_mm, step_tread_mm)
    slope_deg = round(math.degrees(math.acos(cos_a)), 1)

    # Phân chia số bậc & sơ đồ nhịp tính toán theo từng dạng thang
    num_flights = 2
    num_landings = 1
    has_dcn = True
    mid_steps = 0
    f1_steps = math.ceil(n_tot / 2)
    eff_landing_w = float(landing_width_m)
    moment_span_div = 10.0
    moment_sup_div = 12.0
    defl_k = 3.0 / 384.0
    detail_note = "Tách thép chịu kéo góc lõm (neo sâu ≥ 40d vào vùng nén bản thang & chiếu nghỉ)."

    if stype == "1_ve_thang":
        num_flights = 1
        num_landings = 0
        has_dcn = False
        f1_steps = n_tot
        eff_landing_w = 0.0
        flight_run_m = round(max(1, n_tot - 1) * (step_tread_mm / 1000.0), 2)
        calc_span_m = flight_run_m
        moment_span_div = 9.0   # Bản thẳng 1 nhịp tựa 2 dầm sàn -> mô-men nhịp lớn hơn
        moment_sup_div = 12.0
        defl_k = 3.5 / 384.0
        detail_note = "Thang 1 vế thẳng: không có DCN, thép dưới chạy thẳng suốt nhịp neo vào 2 dầm sàn."
    elif stype == "2_ve_chu_L":
        num_flights = 2
        num_landings = 1
        has_dcn = True
        if flight1_steps <= 0 or flight1_steps >= n_tot - 2:
            f1_steps = math.ceil(n_tot * 0.55)
        else:
            f1_steps = int(flight1_steps)
        f2_steps = max(3, n_tot - f1_steps)
        gov_steps = max(f1_steps, f2_steps)
        eff_landing_w = max(float(landing_width_m), float(flight_width_m))
        flight_run_m = round(max(1, gov_steps - 1) * (step_tread_mm / 1000.0), 2)
        # Chiếu nghỉ góc làm việc 2 phương nên truyền nhịp tương đương 0.85 * L_cn
        calc_span_m = round(flight_run_m + 0.85 * eff_landing_w, 2)
        moment_span_div = 10.0
        moment_sup_div = 12.0
        detail_note = (
            f"Thang chữ L ({f1_steps} + {f2_steps} bậc): chiếu nghỉ góc bố trí thép 2 phương đều; "
            f"tính khống chế theo vế dài ({gov_steps} bậc) & tách thép góc lõm."
        )
    elif stype in ("3_ve_chu_U", "3_ve_chu_U_2cn_chia_bac", "3_ve_chu_U_1cn_chia_bac"):
        num_flights = 3
        num_landings = 2
        has_dcn = True
        k_w = max(2, min(3, int(winder_steps_per_landing or 2)))
        winder_steps = (2 * k_w) if stype == "3_ve_chu_U_2cn_chia_bac" else (k_w if stype == "3_ve_chu_U_1cn_chia_bac" else 0)
        mid_steps = max(2, min(int(middle_flight_steps or 3), max(2, n_tot - winder_steps - 6)))
        rem_steps = max(6, n_tot - mid_steps - winder_steps)
        f1_steps = math.ceil(rem_steps / 2)
        f3_steps = rem_steps - f1_steps
        gov_steps = max(f1_steps, f3_steps, mid_steps)
        flight_run_m = round(max(1, gov_steps - 1) * (step_tread_mm / 1000.0), 2)
        calc_span_m = round(flight_run_m + eff_landing_w, 2)
        moment_span_div = 9.5 if winder_steps > 0 else 10.0
        moment_sup_div = 11.5 if winder_steps > 0 else 12.0
        if stype == "3_ve_chu_U_2cn_chia_bac":
            detail_note = (
                f"Thang 3 vế — 2 chiếu nghỉ chia bậc ({f1_steps} + 2 bậc chéo CN1 + {mid_steps} + 2 bậc chéo CN2 + {f3_steps} bậc): "
                f"tăng dày bản & bố trí thép 2 phương tại cả 2 chiếu nghỉ chia bậc, tách thép góc lõm."
            )
        elif stype == "3_ve_chu_U_1cn_chia_bac":
            pos_w = str(winder_landing_pos or "Dưới")
            detail_note = (
                f"Thang 3 vế — 1 chiếu nghỉ chia bậc tại CN {pos_w} ({k_w} bậc chéo, phân bậc {f1_steps}/{mid_steps}/{f3_steps}): "
                f"bố trí thép 2 phương vùng bậc chéo CN {pos_w}, DCN tại CN phẳng còn lại & tách thép góc lõm."
            )
        else:
            detail_note = (
                f"Thang 3 vế ({f1_steps} + {mid_steps} + {f3_steps} bậc, 2 chiếu nghỉ phẳng): "
                f"bố trí 2 dầm chiếu nghỉ đỡ vế giữa & tách thép góc lõm tại cả 2 chiếu nghỉ."
            )
    elif stype == "ban_gap_khuc":
        num_flights = 2
        num_landings = 1
        has_dcn = True
        f1_steps = math.ceil(n_tot / 2)
        flight_run_m = round(max(1, f1_steps - 1) * (step_tread_mm / 1000.0), 2)
        calc_span_m = round(flight_run_m + eff_landing_w, 2)
        # Bản gấp khúc ziczac có hệ số tập trung ứng suất tại góc gãy bậc (~1.15) và độ cứng uốn giảm ~15%
        moment_span_div = 8.7
        moment_sup_div = 10.5
        defl_k = 3.8 / 384.0
        detail_note = (
            "Thang bản gấp khúc (Ziczac): đổ BTCT toàn khối theo biên bậc (không xây bậc gạch), "
            "bố trí cốt thép 2 lớp liên tục + đai kín Ø8a150 ôm từng bậc chống tách góc."
        )
    elif stype == "thang_tron":
        num_flights = 1
        num_landings = 0
        has_dcn = False
        f1_steps = n_tot
        eff_landing_w = 0.0
        r_outer = max(1.1, 0.5 * float(stairwell_width_m))
        r_inner = max(0.35, r_outer - float(flight_width_m))
        r_mean = 0.5 * (r_outer + r_inner)
        arc_run = round(max(2.2, min(max(1, n_tot - 1) * (step_tread_mm / 1000.0), math.pi * r_mean * 1.15)), 2)
        flight_run_m = arc_run
        calc_span_m = round(arc_run * 0.92, 2)
        # Bản cong không gian chịu uốn + cắt + xoắn đồng thời (M, Q, T) ngàm 2 đầu vào DT & CT
        moment_span_div = 8.0
        moment_sup_div = 9.5
        defl_k = 4.2 / 384.0
        detail_note = (
            f"Thang tròn/cong không trụ (R_ngoài≈{r_outer:.2f}m, R_trong≈{r_inner:.2f}m): "
            "bản thang chịu uốn + cắt + xoắn (M, Q, T) đồng thời, không dùng DCN; "
            "bắt buộc bố trí cốt thép 2 lớp + đai kín chống xoắn Ø8a150 và ngàm chặt vào DT & CT."
        )
    elif stype == "thang_xoan_oc":
        num_flights = 1
        num_landings = 0
        has_dcn = False
        f1_steps = n_tot
        eff_landing_w = 0.0
        r_outer = max(0.95, 0.5 * float(stairwell_width_m))
        r_core = max(0.15, min(0.25, 0.16 * r_outer))
        l_cant = max(0.75, min(float(flight_width_m), r_outer - r_core))
        flight_run_m = round(max(1.8, 1.5 * math.pi * (r_core + 0.65 * l_cant)), 2)
        # Bậc console ngàm trụ giữa (tính tương đương dầm/bản console kết hợp bản xoắn liên tục)
        calc_span_m = round(max(1.6, 1.85 * l_cant), 2)
        moment_span_div = 8.2
        moment_sup_div = 6.5
        defl_k = 4.5 / 384.0
        detail_note = (
            f"Thang xoắn ốc có trụ giữa (D_trụ≈{int(round(2*r_core*1000))}mm, R_ngoài≈{r_outer:.2f}m): "
            "bậc làm việc dạng console ngàm trụ (thép lớp trên neo sâu vào lõi trụ); "
            "~80% tải đứng truyền thẳng xuống chân trụ (cần dầm CT/dầm đỡ dưới chân trụ tránh chọc thủng sàn), đỉnh neo vào DT."
        )
    else:  # 2_ve_chu_U
        num_flights = 2
        num_landings = 1
        has_dcn = True
        f1_steps = math.ceil(n_tot / 2)
        flight_run_m = round(max(1, f1_steps - 1) * (step_tread_mm / 1000.0), 2)
        calc_span_m = round(flight_run_m + eff_landing_w, 2)

    if has_landing_beam is not None and not bool(has_landing_beam) and has_dcn:
        has_dcn = False
        calc_span_m = round(calc_span_m * 1.12, 2)
        moment_span_div = min(moment_span_div, 8.5)
        defl_k = max(defl_k, 4.0 / 384.0)
        detail_note = (
            f"{detail_note} Không dùng DCN (bản thang gãy khúc tự mang tựa lên DT & CT): "
            "tăng nhịp tính toán & độ dày kiểm soát võng, bắt buộc tách thép góc gãy neo sâu ≥ 40d."
        )

    # 2. Tải trọng trên bản thang nghiêng (quy đổi về hình chiếu bằng, kN/m²)
    if stype == "ban_gap_khuc":
        # Bản gấp khúc: tổng chiều dài bản BTCT theo đường ziczac = (h_b + b_b) / b_b trên 1m chiếu bằng
        fold_ratio = (step_rise_mm + step_tread_mm) / max(step_tread_mm, 150.0)
        g_waist_k = (waist_thickness_mm / 1000.0) * 25.0 * fold_ratio
        g_steps_k = 0.0  # Không xây bậc gạch
        g_finish_k = 1.1 + 0.015 * 18.0 * fold_ratio
    else:
        g_waist_k = ((waist_thickness_mm / 1000.0) * 25.0) / cos_a
        g_steps_k = 0.5 * (step_rise_mm / 1000.0) * 18.0
        g_finish_k = 1.4 + (0.015 * 18.0) / cos_a

    g_flight_k = g_waist_k + g_steps_k + g_finish_k
    g_flight_d = g_waist_k * 1.1 + g_steps_k * 1.1 + g_finish_k * 1.25

    g_land_k = (waist_thickness_mm / 1000.0) * 25.0 + 1.2
    g_land_d = (waist_thickness_mm / 1000.0) * 25.0 * 1.1 + 1.2 * 1.25

    live = LIVE_LOAD_PRESETS["A1_CAU_THANG"]
    q_live_k = live.qk_kN_m2
    q_live_d = q_live_k * live.gamma_f

    gn = max(0.5, float(gamma_n))
    q_flight_std = round(g_flight_k + q_live_k, 2)
    q_flight_des = round((g_flight_d + q_live_d) * gn, 2)
    q_land_des = round((g_land_d + q_live_d) * gn, 2)

    if eff_landing_w <= 0.01:
        q_eq_des = q_flight_des
        q_eq_std = q_flight_std
    else:
        q_eq_des = (q_flight_des * flight_run_m + q_land_des * eff_landing_w) / max(calc_span_m, 0.5)
        q_eq_std = (q_flight_std * flight_run_m + (g_land_k + q_live_k) * eff_landing_w) / max(calc_span_m, 0.5)

    # 3. Nội lực & cốt thép bản thang
    M_span = round(q_eq_des * (calc_span_m ** 2) / moment_span_div, 2)
    M_sup = round(q_eq_des * (calc_span_m ** 2) / moment_sup_div, 2)

    eff_waist = waist_thickness_mm if stype != "ban_gap_khuc" else max(100, int(waist_thickness_mm * 0.85))
    h0_mm = float(eff_waist - MIN_CONCRETE_COVER_MM["slab"] - 6)
    db, sb, lbl_bot, ok_bot = _select_stair_rebar(M_span, h0_mm, conc.Rb, r_slab.Rs, alpha_r)
    dt, st_sp, lbl_top, ok_top = _select_stair_rebar(M_sup, h0_mm, conc.Rb, r_slab.Rs, alpha_r)
    if stype == "ban_gap_khuc":
        dist_lbl = "Ø8a150 (đai kín bậc)"
    elif stype == "thang_tron":
        dist_lbl = "Ø8a150 (đai kín chống xoắn)"
    elif stype == "thang_xoan_oc":
        dist_lbl = "Ø8a150 (đai xoắn trụ lõi)"
    else:
        dist_lbl = "Ø8a200"

    # 4. Kiểm tra bề rộng khe nứt (§8.2.2) & độ võng bản thang theo độ cứng hiệu dụng §8.2.3 (TCVN 5574:2018)
    from core.design.advanced_tcvn_checks import check_stair_crack_tcvn5574

    gf_st = max(1.05, q_eq_des / max(q_eq_std, 0.5))
    lt_st = max(0.65, min(0.92, (q_eq_std - 0.65 * q_live_k) / max(q_eq_std, 0.5)))
    st_crack = check_stair_crack_tcvn5574(
        eff_waist_mm=eff_waist,
        concrete_grade=concrete_grade,
        rebar_grade=slab_rebar_grade,
        M_span_kNm_m=M_span,
        M_sup_kNm_m=M_sup,
        bot_diam_mm=db,
        bot_as_mm2_m=get_slab_rebar_area_mm2_per_m(db, sb),
        top_diam_mm=dt,
        top_as_mm2_m=get_slab_rebar_area_mm2_per_m(dt, st_sp),
        gamma_f_avg=gf_st,
        long_term_ratio=lt_st,
        a_cov_mm=float(MIN_CONCRETE_COVER_MM["slab"] + 6),
    )
    crack_ok = bool(st_crack["crack_ok"])

    I0 = 1000.0 * (eff_waist ** 3) / 12.0
    _st_zones = st_crack.get("zones") or {}
    _d_st_mid = float((_st_zones.get("Nhịp bản thang") or {}).get("D_eff_Nmm2", 0.0) or 0.0)
    _d_st_sup = float((_st_zones.get("Gối bản thang") or {}).get("D_eff_Nmm2", 0.0) or 0.0)
    if _d_st_mid > 1e6 and _d_st_sup > 1e6:
        B_eff = min(_d_st_mid, 0.65 * _d_st_mid + 0.35 * _d_st_sup)
    elif _d_st_mid > 1e6:
        B_eff = _d_st_mid
    else:
        B_eff = 0.35 * conc.Eb * I0
    L_mm = calc_span_m * 1000.0
    f_est = round(defl_k * q_eq_std * (L_mm ** 4) / B_eff, 2)
    allow_lim = DEFLECTION_LIMITS["san_dam_L_6m"] if calc_span_m > 3.0 else DEFLECTION_LIMITS["san_dam_L_3m"]
    f_allow = round(L_mm * allow_lim, 2)
    defl_ok = f_est <= f_allow

    # 5. Thiết kế Dầm chiếu nghỉ (nếu dạng thang có chiếu nghỉ)
    if has_dcn:
        # Thang 3 vế: mỗi DCN nhận thêm phản lực từ vế giữa (~1.25x tải chiếu nghỉ 2 vế)
        dcn_factor = 1.25 if stype in ("3_ve_chu_U", "3_ve_chu_U_2cn_chia_bac", "3_ve_chu_U_1cn_chia_bac") else 1.0
        reaction_from_stair_kN_m = 0.5 * q_eq_des * calc_span_m * dcn_factor
        beam_sw = (landing_beam_b_mm / 1000.0) * (landing_beam_h_mm / 1000.0) * 25.0 * 1.1 * gn
        wall_h_dcn = max(0.5, story_height_m - landing_beam_h_mm / 1000.0)
        wall_on_beam = calc_wall_line_load(wall_h_dcn, wall_on_landing_beam_mm)["gd_kN_m"] * gn
        q_dcn = reaction_from_stair_kN_m + beam_sw + wall_on_beam

        M_dcn_mid = round(q_dcn * (stairwell_width_m ** 2) / 10.0, 2)
        M_dcn_sup = round(q_dcn * (stairwell_width_m ** 2) / 12.0, 2)
        V_dcn = round(0.5 * q_dcn * stairwell_width_m, 2)

        dcn_res = design_beam(
            beam_id=f"DCN-{stair_id}",
            story_name=story_name,
            span_m=stairwell_width_m,
            b_mm=landing_beam_b_mm,
            h_mm=landing_beam_h_mm,
            M_left_neg_kNm=M_dcn_sup,
            M_mid_pos_kNm=M_dcn_mid,
            M_right_neg_kNm=M_dcn_sup,
            V_max_kN=V_dcn,
            concrete_grade=concrete_grade,
            main_rebar_grade=main_rebar_grade,
            stirrup_rebar_grade=stirrup_rebar_grade,
        )
        dcn_size = f"{landing_beam_b_mm}×{landing_beam_h_mm}" + (f" ({num_landings} DCN)" if num_landings > 1 else "")
        dcn_top = dcn_res.top_left.rebar_label
        dcn_bot = dcn_res.bot_mid.rebar_label
        dcn_st = dcn_res.shear.label
        dcn_status = dcn_res.overall_status
        dcn_ok = dcn_res.overall_status == "ĐẠT"
    else:
        dcn_size = "Không dùng DCN"
        dcn_top = "—"
        dcn_bot = "—"
        dcn_st = "—"
        dcn_status = "ĐẠT"
        dcn_ok = True

    notes = []
    if not (580 <= ergo <= 650):
        notes.append(f"Công thái học 2h+b = {ergo}mm (chuẩn khuyến nghị 600–640mm)")
    if not defl_ok:
        notes.append(f"Độ võng bản thang {f_est}mm > {f_allow}mm — tăng dày bản thang")
    if not crack_ok:
        notes.append(
            f"Bề rộng khe nứt bản thang a_crc = {st_crack['a_crc_long_mm']:.3f}mm > {st_crack['a_crc_allow_long_mm']:.2f}mm "
            "— tăng chiều dày bản thang hoặc giảm bước thép"
        )
    if has_dcn and not dcn_ok:
        notes.append("Dầm chiếu nghỉ không đạt — tăng tiết diện DCN")

    all_ok = ok_bot and ok_top and defl_ok and crack_ok and dcn_ok

    return StairDesignResult(
        stair_id=stair_id,
        story_name=story_name,
        story_height_m=story_height_m,
        total_steps=n_tot,
        step_rise_mm=step_rise_mm,
        step_tread_mm=step_tread_mm,
        ergonomic_2h_b_mm=ergo,
        slope_deg=slope_deg,
        flight_width_m=flight_width_m,
        flight_run_m=flight_run_m,
        landing_width_m=round(eff_landing_w, 2),
        calc_span_m=calc_span_m,
        waist_thickness_mm=waist_thickness_mm,
        q_flight_design_kN_m2=q_flight_des,
        q_landing_design_kN_m2=q_land_des,
        M_span_kNm_m=M_span,
        M_sup_kNm_m=M_sup,
        main_bot_diam_mm=db,
        main_bot_spacing_mm=sb,
        main_bot_label=lbl_bot,
        top_sup_diam_mm=dt,
        top_sup_spacing_mm=st_sp,
        top_sup_label=lbl_top,
        dist_rebar_label=dist_lbl,
        est_deflection_mm=f_est,
        allow_deflection_mm=f_allow,
        deflection_ok=defl_ok,
        landing_beam_size=dcn_size,
        landing_beam_top=dcn_top,
        landing_beam_bot=dcn_bot,
        landing_beam_stirrup=dcn_st,
        landing_beam_status=dcn_status,
        overall_status="ĐẠT" if all_ok else "KHÔNG ĐẠT",
        note="; ".join(notes) if notes else f"{stype_name} — ĐẠT toàn diện",
        stair_type_code=stype,
        stair_type_name=stype_name,
        num_flights=num_flights,
        num_landings=num_landings,
        has_landing_beam=has_dcn,
        flight1_steps=int(f1_steps),
        middle_flight_steps=int(mid_steps),
        step_detail_note=detail_note,
        gamma_n=round(gn, 3),
        M_crc_kNm_m=st_crack["M_crc_kNm_m"],
        a_crc_long_mm=st_crack["a_crc_long_mm"],
        a_crc_short_mm=st_crack["a_crc_short_mm"],
        a_crc_allow_long_mm=st_crack["a_crc_allow_long_mm"],
        a_crc_allow_short_mm=st_crack["a_crc_allow_short_mm"],
        crack_ok=crack_ok,
    )


def design_two_flight_staircase(
    stair_id: str,
    story_name: str,
    story_height_m: float,
    total_steps: int,
    step_tread_mm: float,
    flight_width_m: float,
    landing_width_m: float,
    stairwell_width_m: float,
    waist_thickness_mm: int,
    concrete_grade: str,
    slab_rebar_grade: str,
    main_rebar_grade: str,
    stirrup_rebar_grade: str,
    landing_beam_b_mm: int = 200,
    landing_beam_h_mm: int = 300,
    wall_on_landing_beam_mm: int = 100,
    gamma_n: float = 1.0,
) -> StairDesignResult:
    """Hàm tương thích ngược cho cầu thang bộ 2 vế chữ U."""
    return design_staircase(
        stair_id=stair_id,
        story_name=story_name,
        story_height_m=story_height_m,
        total_steps=total_steps,
        step_tread_mm=step_tread_mm,
        flight_width_m=flight_width_m,
        landing_width_m=landing_width_m,
        stairwell_width_m=stairwell_width_m,
        waist_thickness_mm=waist_thickness_mm,
        concrete_grade=concrete_grade,
        slab_rebar_grade=slab_rebar_grade,
        main_rebar_grade=main_rebar_grade,
        stirrup_rebar_grade=stirrup_rebar_grade,
        stair_type_code="2_ve_chu_U",
        landing_beam_b_mm=landing_beam_b_mm,
        landing_beam_h_mm=landing_beam_h_mm,
        wall_on_landing_beam_mm=wall_on_landing_beam_mm,
        gamma_n=gamma_n,
    )


def calc_stairwell_plan_loads(info: Any, story_index: int = 0) -> Dict[str, Any]:
    """
    Wrapper dùng chung 100% cùng lõi `core.loads.dead_live_load.calc_stairwell_plan_loads`
    để số liệu tải cầu thang tại Tab 1, Bước 2 (Truyền tải), Bước 3 (FEM) & Bước 4 khớp tuyệt đối.
    """
    from config.load_standards import IMPORTANCE_FACTORS
    from core.loads.dead_live_load import calc_stairwell_plan_loads as _calc_core_stair_loads

    sw = info.stairwell
    s_idx = max(0, min(int(story_index), len(info.stories) - 1)) if info.stories else 0
    H_m = float(info.stories[s_idx].height_m) if info.stories else 3.4
    gamma_n = float(IMPORTANCE_FACTORS.get(info.importance_class, 1.0))

    bay_lx = float(info.grid.x_spans_m[sw.bay_ix])
    bay_ly = float(info.grid.y_spans_m[sw.bay_iy])
    sw_rect = info.get_stairwell_rect_in_bay(s_idx, sw.bay_ix, sw.bay_iy)
    if sw_rect is not None:
        wx = max(0.8, float(sw_rect[2] - sw_rect[0]))
        ly = max(0.8, float(sw_rect[3] - sw_rect[1]))
    elif sw.full_bay:
        wx, ly = bay_lx, bay_ly
    else:
        wx = min(max(0.8, float(sw.width_m)), bay_lx)
        ly = min(max(0.8, float(sw.length_m)), bay_ly)

    A_well = max(0.64, wx * ly)
    sd = str(sw.span_direction or "Y").upper()
    well_span_dcn = wx if sd == "Y" else ly

    res = _calc_core_stair_loads(
        story_height_m=H_m,
        stairwell=sw,
        well_area_m2=A_well,
        well_span_dcn_m=well_span_dcn,
    )
    # Áp dụng hệ số tầm quan trọng γ_n đồng bộ với Tab 2 & Tab 3
    res["gd_eq_kN_m2"] = round(res["total_gd"] * gamma_n, 2)
    res["qd_eq_kN_m2"] = round(res["qd"] * gamma_n, 2)
    res["G_tot_d_kN"] = round(res["G_tot_d_kN"] * gamma_n, 1)
    res["Q_tot_d_kN"] = round(res["Q_tot_d_kN"] * gamma_n, 1)
    res["P_des_kN"] = round((res["G_tot_d_kN"] + res["Q_tot_d_kN"]), 1)
    return res

