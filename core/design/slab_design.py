"""Tính toán, bố trí cốt thép bản sàn (TCVN 5574:2018) và kiểm tra độ võng (TCVN 2737:2023) — Đồng bộ γ_n."""

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Tuple

from config.boq_norms import MIN_CONCRETE_COVER_MM
from config.load_standards import DEFLECTION_LIMITS
from config.materials import calc_alpha_R, get_concrete, get_rebar
from config.rebar_catalog import (
    REBAR_CATALOG,
    SLAB_DIAMETERS,
    get_slab_rebar_area_mm2_per_m,
)
from core.analysis.slab_analysis import SlabInternalForces, analyze_slab_panel
from core.loads.dead_live_load import SlabLayer, calc_slab_loads
from models.geometry_model import SlabPanel

STANDARD_SPACINGS_MM: List[int] = [200, 180, 150, 120, 100]


@dataclass
class StripRebarDesign:
    moment_kNm_m: float
    h0_mm: float
    alpha_m: float
    As_calc_mm2_m: float
    As_req_mm2_m: float
    diameter_mm: int
    spacing_mm: int
    As_prov_mm2_m: float
    label: str
    ok: bool
    note: str = ""


@dataclass
class SlabDesignResult:
    panel_id: str
    story_name: str
    slab_type: str
    lx_m: float
    ly_m: float
    thickness_mm: int
    edge_condition: str
    q_std_kN_m2: float
    q_design_kN_m2: float
    forces: SlabInternalForces
    bot_short: StripRebarDesign
    bot_long: StripRebarDesign
    top_short: StripRebarDesign
    top_long: StripRebarDesign
    est_deflection_mm: float
    allow_deflection_mm: float
    deflection_ok: bool
    overall_status: str
    gamma_n: float = 1.0
    # Kiểm tra bề rộng vết nứt SLS (TCVN 5574:2018 §8.2.2)
    M_crc_kNm_m: float = 0.0
    a_crc_long_mm: float = 0.0
    a_crc_short_mm: float = 0.0
    a_crc_allow_long_mm: float = 0.30
    a_crc_allow_short_mm: float = 0.40
    crack_ok: bool = True
    crack_governing_zone: str = "Chưa nứt"
    D_eff_kNm2: float = 0.0
    deflection_method: str = "TCVN 5574:2018 §8.2.3 (độ cong trước/sau nứt)"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _select_slab_rebar(
    as_req_mm2_m: float,
    thickness_mm: int,
    preferred_diameters: List[int] | None = None,
) -> Tuple[int, int, float, str]:
    """
    Chọn phương án thép (đường kính d, bước rải a) nhẹ nhất thỏa mãn:
    - As_prov >= As_req
    - Khoảng cách tối đa a_max <= min(200mm, 1.5 * h_s) theo TCVN 5574:2018.
    """
    diams = preferred_diameters or SLAB_DIAMETERS
    max_spacing = min(200, int(1.5 * thickness_mm))
    valid_spacings = [s for s in STANDARD_SPACINGS_MM if s <= max_spacing]
    if not valid_spacings:
        valid_spacings = [100]

    candidates = []
    for d in diams:
        for s in valid_spacings:
            as_prov = get_slab_rebar_area_mm2_per_m(d, s)
            if as_prov >= as_req_mm2_m:
                weight_per_m2 = REBAR_CATALOG[d].weight_kg_per_m * (1000.0 / s)
                candidates.append((weight_per_m2, d, s, as_prov))

    if candidates:
        candidates.sort(key=lambda item: (item[0], item[1]))
        _, best_d, best_s, best_as = candidates[0]
        return best_d, best_s, best_as, f"Ø{best_d}a{best_s}"

    max_d = diams[-1]
    min_s = valid_spacings[-1]
    max_as = get_slab_rebar_area_mm2_per_m(max_d, min_s)
    return max_d, min_s, max_as, f"Ø{max_d}a{min_s} (Vượt giới hạn)"


def _design_strip_1m(
    moment_kNm_m: float,
    thickness_mm: int,
    h0_mm: float,
    Rb_MPa: float,
    Rs_MPa: float,
    alpha_R: float,
    is_constructive_only: bool = False,
) -> StripRebarDesign:
    """Tính cốt thép cho dải bản rộng b = 1000 mm theo TCVN 5574:2018."""
    b_mm = 1000.0
    mu_min = 0.001
    as_min = round(mu_min * b_mm * h0_mm, 1)

    if moment_kNm_m <= 0.001 or is_constructive_only:
        d, s, as_prov, label = _select_slab_rebar(as_min, thickness_mm, preferred_diameters=[8, 10])
        return StripRebarDesign(
            moment_kNm_m=round(moment_kNm_m, 3),
            h0_mm=h0_mm,
            alpha_m=0.0,
            As_calc_mm2_m=0.0,
            As_req_mm2_m=as_min,
            diameter_mm=d,
            spacing_mm=s,
            As_prov_mm2_m=as_prov,
            label=f"{label} (CT)",
            ok=True,
            note="Bố trí theo cấu tạo tối thiểu",
        )

    alpha_m = (moment_kNm_m * 1e6) / (Rb_MPa * b_mm * (h0_mm ** 2))
    if alpha_m > alpha_R:
        return StripRebarDesign(
            moment_kNm_m=round(moment_kNm_m, 3),
            h0_mm=h0_mm,
            alpha_m=round(alpha_m, 4),
            As_calc_mm2_m=0.0,
            As_req_mm2_m=0.0,
            diameter_mm=12,
            spacing_mm=100,
            As_prov_mm2_m=0.0,
            label="KHÔNG ĐẠT",
            ok=False,
            note=f"αm ({alpha_m:.3f}) > αR ({alpha_R:.3f}): Cần tăng chiều dày sàn",
        )

    xi = 1.0 - math.sqrt(max(0.0, 1.0 - 2.0 * alpha_m))
    as_calc = round((xi * Rb_MPa * b_mm * h0_mm) / Rs_MPa, 1)
    as_req = max(as_calc, as_min)

    d, s, as_prov, label = _select_slab_rebar(as_req, thickness_mm)
    is_ok = as_prov >= as_req
    return StripRebarDesign(
        moment_kNm_m=round(moment_kNm_m, 3),
        h0_mm=h0_mm,
        alpha_m=round(alpha_m, 4),
        As_calc_mm2_m=as_calc,
        As_req_mm2_m=as_req,
        diameter_mm=d,
        spacing_mm=s,
        As_prov_mm2_m=as_prov,
        label=label,
        ok=is_ok,
        note="" if is_ok else "Vượt diện tích thép tối đa Ø12a100 — tăng chiều dày sàn",
    )


def _estimate_deflection_mm(
    l1_m: float,
    thickness_mm: int,
    q_std_kN_m2: float,
    Eb_MPa: float,
    edge_condition: str,
    slab_type: str,
    cantilever_edge_line_load_std_kN_m: float = 0.0,
    D_eff_Nmm2: float | None = None,
) -> Tuple[float, float, bool]:
    """Tính độ võng dài hạn theo độ cứng hiệu dụng trước/sau nứt §8.2.3 TCVN 5574:2018 (fallback 0.35·Eb·I0)."""
    b_mm = 1000.0
    I0_mm4 = b_mm * (thickness_mm ** 3) / 12.0
    B_eff_Nmm2 = float(D_eff_Nmm2) if (D_eff_Nmm2 is not None and float(D_eff_Nmm2) > 1e6) else (0.35 * Eb_MPa * I0_mm4)

    L_mm = l1_m * 1000.0
    q_N_mm = q_std_kN_m2

    if edge_condition == "cong_xon":
        p_tip_N = max(0.0, float(cantilever_edge_line_load_std_kN_m)) * 1000.0
        f_mm = (q_N_mm * (L_mm ** 4)) / (8.0 * B_eff_Nmm2) + (p_tip_N * (L_mm ** 3)) / (3.0 * B_eff_Nmm2)
        # TCVN 2737:2023 Phụ lục G: công-xôn tính theo nhịp quy đổi 2*L_cx với giới hạn 1/200 => [f] = 2*L/200 = L/100
        allow_mm = round((2.0 * L_mm) / 200.0, 2)
    else:
        if edge_condition == "4_khop":
            k_def = 5.0 / 384.0
        elif edge_condition == "2_ngam_ke":
            k_def = 2.0 / 384.0
        else:
            k_def = 1.2 / 384.0

        two_way_factor = 0.65 if slab_type == "Sàn 2 phương" else 1.0
        f_mm = two_way_factor * k_def * (q_N_mm * (L_mm ** 4)) / B_eff_Nmm2

        if l1_m <= 1.0:
            ratio_lim = DEFLECTION_LIMITS["san_dam_L_le_1m"]
        elif l1_m <= 3.0:
            ratio_lim = DEFLECTION_LIMITS["san_dam_L_3m"]
        elif l1_m <= 6.0:
            ratio_lim = DEFLECTION_LIMITS["san_dam_L_6m"]
        else:
            ratio_lim = DEFLECTION_LIMITS["san_dam_L_gt_6m"]
        allow_mm = L_mm * ratio_lim

    return round(f_mm, 2), round(allow_mm, 2), f_mm <= allow_mm


def design_slab_panel(
    panel: SlabPanel,
    concrete_grade: str,
    rebar_grade: str,
    finishing_layers: List[SlabLayer] | None = None,
    partition_load_kN_m2: float = 0.0,
    cantilever_edge_line_load_kN_m: float = 0.0,
    extra_dead_kN_m2: float = 0.0,
    qk_override_kN_m2: float | None = None,
    gamma_n: float = 1.0,
) -> SlabDesignResult:
    """Chạy trọn bộ tính tải (có γ_n cho ULS, không nhân γ_n cho SLS) -> nội lực -> thép sàn -> kiểm tra võng."""
    conc = get_concrete(concrete_grade)
    rebar = get_rebar(rebar_grade)
    alpha_r = calc_alpha_R(rebar.name)
    gn = max(0.5, float(gamma_n))

    loads = calc_slab_loads(
        thickness_mm=panel.thickness_mm,
        usage_code=panel.usage,
        finishing_layers=finishing_layers,
        partition_load_kN_m2=partition_load_kN_m2,
        extra_dead_kN_m2=extra_dead_kN_m2,
        qk_override_kN_m2=qk_override_kN_m2,
    )

    q_des_eff = round(loads["total_design_kN_m2"] * gn, 3)
    cant_eff = round(cantilever_edge_line_load_kN_m * 1.1 * gn, 3)

    forces = analyze_slab_panel(
        lx_m=panel.lx_m,
        ly_m=panel.ly_m,
        q_design_kN_m2=q_des_eff,
        edge_condition=panel.edge_condition,
        cantilever_edge_line_load_kN_m=cant_eff,
    )

    # TCVN 2737:2023 Bảng 4 (Mục 9): Ban công kiểm tra thêm ca hoạt tải dải mép 4.0 kN/m² (q_d=5.2, γf=1.3) rộng 0.8m
    if (
        panel.edge_condition == "cong_xon"
        and panel.usage == "A1_BAN_CONG"
        and (qk_override_kN_m2 is None or float(qk_override_kN_m2) < 0.0)
    ):
        l_cx = float(panel.lx_m)
        w_strip = min(0.8, l_cx)
        m_live_a = 0.5 * (loads["qd"] * gn) * (l_cx ** 2)
        m_live_b = (5.2 * gn) * w_strip * (l_cx - 0.5 * w_strip)
        v_live_a = (loads["qd"] * gn) * l_cx
        v_live_b = (5.2 * gn) * w_strip
        if m_live_b > m_live_a:
            forces.MI_sup_kNm_m = round(forces.MI_sup_kNm_m + (m_live_b - m_live_a), 3)
        if v_live_b > v_live_a:
            forces.V_max_kN_m = round(forces.V_max_kN_m + (v_live_b - v_live_a), 3)

    cover = MIN_CONCRETE_COVER_MM["slab"]
    h0_short = float(panel.thickness_mm - cover - 5)
    h0_long = float(panel.thickness_mm - cover - 15)

    bot_short = _design_strip_1m(
        forces.M1_span_kNm_m,
        panel.thickness_mm,
        h0_short,
        conc.Rb,
        rebar.Rs,
        alpha_r,
        is_constructive_only=(panel.edge_condition == "cong_xon"),
    )
    bot_long = _design_strip_1m(
        forces.M2_span_kNm_m,
        panel.thickness_mm,
        h0_long,
        conc.Rb,
        rebar.Rs,
        alpha_r,
        is_constructive_only=(forces.slab_type != "Sàn 2 phương"),
    )
    top_short = _design_strip_1m(
        forces.MI_sup_kNm_m,
        panel.thickness_mm,
        h0_short,
        conc.Rb,
        rebar.Rs,
        alpha_r,
        is_constructive_only=(panel.edge_condition == "4_khop"),
    )
    top_long = _design_strip_1m(
        forces.MII_sup_kNm_m,
        panel.thickness_mm,
        h0_long,
        conc.Rb,
        rebar.Rs,
        alpha_r,
        is_constructive_only=(forces.slab_type != "Sàn 2 phương" or panel.edge_condition == "4_khop"),
    )

    from core.design.advanced_tcvn_checks import check_slab_crack_tcvn5574

    q_std_tot = max(0.5, float(loads["total_std_kN_m2"]))
    gf_eff = max(1.05, q_des_eff / q_std_tot)
    qk_val = float(loads.get("qk", 0.0) or 0.0)
    gk_val = max(0.0, q_std_tot - qk_val)
    lt_ratio = max(0.65, min(0.95, (gk_val + 0.35 * qk_val) / q_std_tot))
    crack_res = check_slab_crack_tcvn5574(
        thickness_mm=panel.thickness_mm,
        concrete_grade=concrete_grade,
        rebar_grade=rebar_grade,
        zones=[
            {"name": "Nhịp L1", "moment_kNm_m": forces.M1_span_kNm_m, "As_prov_mm2_m": bot_short.As_prov_mm2_m, "diameter_mm": bot_short.diameter_mm, "a_cov_mm": cover + 5.0},
            {"name": "Gối L1", "moment_kNm_m": forces.MI_sup_kNm_m, "As_prov_mm2_m": top_short.As_prov_mm2_m, "diameter_mm": top_short.diameter_mm, "a_cov_mm": cover + 5.0},
            {"name": "Nhịp L2", "moment_kNm_m": forces.M2_span_kNm_m, "As_prov_mm2_m": bot_long.As_prov_mm2_m, "diameter_mm": bot_long.diameter_mm, "a_cov_mm": cover + 15.0},
            {"name": "Gối L2", "moment_kNm_m": forces.MII_sup_kNm_m, "As_prov_mm2_m": top_long.As_prov_mm2_m, "diameter_mm": top_long.diameter_mm, "a_cov_mm": cover + 15.0},
        ],
        gamma_f_avg=gf_eff,
        long_term_ratio=lt_ratio,
    )
    crack_ok = bool(crack_res["crack_ok"])

    # Lấy độ cứng uốn hiệu dụng dài hạn D_eff theo độ cong trước/sau nứt §8.2.3 TCVN 5574:2018
    _zmap = crack_res.get("zones") or {}
    _d_mid = float((_zmap.get("Nhịp L1") or {}).get("D_eff_Nmm2", 0.0) or 0.0)
    _d_sup = float((_zmap.get("Gối L1") or {}).get("D_eff_Nmm2", 0.0) or 0.0)
    if panel.edge_condition == "cong_xon":
        _d_eff_use = _d_sup if _d_sup > 1e6 else None
    elif _d_mid > 1e6 and _d_sup > 1e6 and panel.edge_condition != "4_khop":
        # Xét ảnh hưởng giảm độ cứng khi gối nứt (trung bình có trọng số 0.65 nhịp + 0.35 gối, không lớn hơn nhịp)
        _d_eff_use = min(_d_mid, 0.65 * _d_mid + 0.35 * _d_sup)
    else:
        _d_eff_use = _d_mid if _d_mid > 1e6 else None

    f_est, f_allow, defl_ok = _estimate_deflection_mm(
        l1_m=forces.l1_m,
        thickness_mm=panel.thickness_mm,
        q_std_kN_m2=loads["total_std_kN_m2"],
        Eb_MPa=conc.Eb,
        edge_condition=panel.edge_condition,
        slab_type=forces.slab_type,
        cantilever_edge_line_load_std_kN_m=cantilever_edge_line_load_kN_m,
        D_eff_Nmm2=_d_eff_use,
    )

    all_rebar_ok = all([bot_short.ok, bot_long.ok, top_short.ok, top_long.ok])
    if not all_rebar_ok:
        status = "KHÔNG ĐẠT (Chịu lực)"
    elif not defl_ok and not crack_ok:
        status = "CẢNH BÁO (Vượt võng & nứt)"
    elif not defl_ok:
        status = "CẢNH BÁO (Vượt võng)"
    elif not crack_ok:
        status = "CẢNH BÁO (Vượt nứt a_crc)"
    else:
        status = "ĐẠT"

    return SlabDesignResult(
        panel_id=panel.id,
        story_name=panel.story_name,
        slab_type=forces.slab_type,
        lx_m=panel.lx_m,
        ly_m=panel.ly_m,
        thickness_mm=panel.thickness_mm,
        edge_condition=panel.edge_condition,
        q_std_kN_m2=loads["total_std_kN_m2"],
        q_design_kN_m2=q_des_eff,
        forces=forces,
        bot_short=bot_short,
        bot_long=bot_long,
        top_short=top_short,
        top_long=top_long,
        est_deflection_mm=f_est,
        allow_deflection_mm=f_allow,
        deflection_ok=defl_ok,
        overall_status=status,
        gamma_n=round(gn, 3),
        M_crc_kNm_m=crack_res["M_crc_kNm_m"],
        a_crc_long_mm=crack_res["a_crc_long_mm"],
        a_crc_short_mm=crack_res["a_crc_short_mm"],
        a_crc_allow_long_mm=crack_res["a_crc_allow_long_mm"],
        a_crc_allow_short_mm=crack_res["a_crc_allow_short_mm"],
        crack_ok=crack_ok,
        crack_governing_zone=crack_res["governing_zone"],
        D_eff_kNm2=round(_d_eff_use / 1e9, 2) if _d_eff_use else 0.0,
    )
