"""Tính toán, bố trí cốt thép bản sàn (TCVN 5574:2018) và kiểm tra độ võng (TCVN 2737:2023)."""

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

    # Nếu quá lớn vượt quá D12a100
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
    mu_min = 0.001  # Hàm lượng cốt thép tối thiểu 0.1% cho bản sàn (TCVN 5574:2018)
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
) -> Tuple[float, float, bool]:
    """
    Ước tính độ võng dài hạn kể đến suy giảm độ cứng do nứt & từ biến (B_eff ≈ 0.35 * Eb * I0)
    và so sánh với giới hạn [f/L] theo Phụ lục G - TCVN 2737:2023.
    """
    b_mm = 1000.0
    I0_mm4 = b_mm * (thickness_mm ** 3) / 12.0
    B_eff_Nmm2 = 0.35 * Eb_MPa * I0_mm4  # Độ cứng uốn quy đổi sau nứt & từ biến

    L_mm = l1_m * 1000.0
    q_N_mm = q_std_kN_m2  # 1 kN/m2 trên dải 1m = 1 N/mm

    if edge_condition == "cong_xon":
        # Công xôn: f = q*L^4 / (8 * B)
        f_mm = (q_N_mm * (L_mm ** 4)) / (8.0 * B_eff_Nmm2)
        allow_mm = (2.0 * L_mm) * DEFLECTION_LIMITS["cong_xon_ban_cong"]
    else:
        # Hệ số độ võng đàn hồi phụ thuộc điều kiện biên & làm việc 1/2 phương
        if edge_condition == "4_khop":
            k_def = 5.0 / 384.0
        elif edge_condition == "2_ngam_ke":
            k_def = 2.0 / 384.0
        else:  # 4_ngam hoặc 3_ngam_1_khop
            k_def = 1.2 / 384.0

        # Giảm độ võng khi làm việc 2 phương
        two_way_factor = 0.65 if slab_type == "Sàn 2 phương" else 1.0
        f_mm = two_way_factor * k_def * (q_N_mm * (L_mm ** 4)) / B_eff_Nmm2

        # Giới hạn độ võng theo Phụ lục G - TCVN 2737:2023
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
) -> SlabDesignResult:
    """Chạy trọn bộ tính tải -> nội lực -> thép sàn -> kiểm tra võng cho 1 ô sàn."""
    conc = get_concrete(concrete_grade)
    rebar = get_rebar(rebar_grade)
    alpha_r = calc_alpha_R(rebar.name)

    loads = calc_slab_loads(
        thickness_mm=panel.thickness_mm,
        usage_code=panel.usage,
        finishing_layers=finishing_layers,
        partition_load_kN_m2=partition_load_kN_m2,
    )

    forces = analyze_slab_panel(
        lx_m=panel.lx_m,
        ly_m=panel.ly_m,
        q_design_kN_m2=loads["total_design_kN_m2"],
        edge_condition=panel.edge_condition,
        cantilever_edge_line_load_kN_m=cantilever_edge_line_load_kN_m,
    )

    cover = MIN_CONCRETE_COVER_MM["slab"]
    h0_short = float(panel.thickness_mm - cover - 5)   # Lớp ngoài (phương ngắn, giả thiết Ø10)
    h0_long = float(panel.thickness_mm - cover - 15)   # Lớp trong (phương dài)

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

    f_est, f_allow, defl_ok = _estimate_deflection_mm(
        l1_m=forces.l1_m,
        thickness_mm=panel.thickness_mm,
        q_std_kN_m2=loads["total_std_kN_m2"],
        Eb_MPa=conc.Eb,
        edge_condition=panel.edge_condition,
        slab_type=forces.slab_type,
    )

    all_rebar_ok = all([bot_short.ok, bot_long.ok, top_short.ok, top_long.ok])
    if all_rebar_ok and defl_ok:
        status = "ĐẠT"
    elif not all_rebar_ok:
        status = "KHÔNG ĐẠT (Chịu lực)"
    else:
        status = "CẢNH BÁO (Vượt võng)"

    return SlabDesignResult(
        panel_id=panel.id,
        story_name=panel.story_name,
        slab_type=forces.slab_type,
        lx_m=panel.lx_m,
        ly_m=panel.ly_m,
        thickness_mm=panel.thickness_mm,
        edge_condition=panel.edge_condition,
        q_std_kN_m2=loads["total_std_kN_m2"],
        q_design_kN_m2=loads["total_design_kN_m2"],
        forces=forces,
        bot_short=bot_short,
        bot_long=bot_long,
        top_short=top_short,
        top_long=top_long,
        est_deflection_mm=f_est,
        allow_deflection_mm=f_allow,
        deflection_ok=defl_ok,
        overall_status=status,
    )