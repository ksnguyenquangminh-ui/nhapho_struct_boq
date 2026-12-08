"""Tính toán Hệ thống Tiếp địa An toàn Điện & Chống sét lan truyền SPD (QCVN 12:2014 / TCVN 9385:2012)."""

from __future__ import annotations

import math
from typing import List, Tuple

from core.mep.mep_models import GroundingResult

# Hệ số sử dụng cọc nối đất thẳng hàng (tỉ số khoảng cách a/L = 2.0 theo TCVN 9385:2012)
_ETA_ROD_MAP = {
    1: 1.00,
    2: 0.85,
    3: 0.78,
    4: 0.74,
    5: 0.70,
    6: 0.67,
    8: 0.62,
    10: 0.58,
    12: 0.55,
    16: 0.51,
    20: 0.48,
}

# Hệ số sử dụng của băng đồng ngang liên kết (TCVN 9385:2012)
_ETA_STRIP_MAP = {
    2: 0.78,
    4: 0.66,
    6: 0.60,
    8: 0.55,
    10: 0.52,
    12: 0.49,
    16: 0.46,
    20: 0.43,
}


def _interp_table(table: dict[int, float], n_rods: int, floor_val: float = 0.40) -> float:
    keys = sorted(table.keys())
    if n_rods <= keys[0]:
        return table[keys[0]]
    if n_rods >= keys[-1]:
        return max(floor_val, table[keys[-1]] - 0.004 * (n_rods - keys[-1]))
    for i in range(len(keys) - 1):
        k0, k1 = keys[i], keys[i + 1]
        if k0 <= n_rods <= k1:
            t = (n_rods - k0) / float(k1 - k0)
            return round(table[k0] + t * (table[k1] - table[k0]), 3)
    return 0.55


def _interp_eta(n_rods: int, spacing_to_len: float = 2.0) -> float:
    base = _interp_table(_ETA_ROD_MAP, n_rods, floor_val=0.42)
    if spacing_to_len < 1.8:
        # Chiết giảm hệ số sử dụng khi khoảng cách cọc a/L < 2 (ví dụ nối cọc sâu 4.8m trên lô đất nhà phố)
        ratio = max(0.82, min(1.0, 0.86 + 0.14 * (spacing_to_len - 1.0)))
        return round(base * ratio, 3)
    return base


def select_pe_conductor_mm2(phase_mm2: float) -> float:
    """Chọn tiết diện dây bảo vệ PE theo TCVN 7447-5-54 (IEC 60364-5-54)."""
    if phase_mm2 <= 16.0:
        return float(phase_mm2)
    if phase_mm2 <= 35.0:
        return 16.0
    return float(max(16.0, phase_mm2 / 2.0))


def _calc_single_rod_ohm(
    rho: float,
    rod_len_m: float,
    rod_diam_m: float,
    burial_depth_m: float,
    use_gem: bool = False,
    gem_diam_m: float = 0.20,
    rho_gem: float = 2.0,
) -> float:
    """Điện trở 1 cọc thẳng đứng theo Dwight / TCVN 9385:2012 (có tùy chọn bọc GEM trụ đồng tâm IEEE Std 80)."""
    t_center = burial_depth_m + 0.5 * rod_len_m
    geom_tail = 0.5 * math.log((4.0 * t_center + rod_len_m) / max(4.0 * t_center - rod_len_m, 1e-6))
    if not use_gem:
        return (rho / (2.0 * math.pi * rod_len_m)) * (math.log((2.0 * rod_len_m) / rod_diam_m) + geom_tail)
    term_gem = rho_gem * math.log(max(gem_diam_m / rod_diam_m, 1.05))
    term_soil = rho * (math.log((2.0 * rod_len_m) / gem_diam_m) + geom_tail)
    return (term_gem + term_soil) / (2.0 * math.pi * rod_len_m)


def _calc_combined_resistance(
    rho: float,
    n_rods: int,
    rod_len_m: float,
    rod_diam_m: float,
    spacing_m: float,
    burial_depth_m: float,
    use_gem: bool = False,
) -> Tuple[float, float, float, float]:
    """Trả về (R_1_coc, eta_coc, R_bang_dong, R_tong_hop) tính song song hệ cọc + băng đồng ngang."""
    r1 = _calc_single_rod_ohm(rho, rod_len_m, rod_diam_m, burial_depth_m, use_gem=use_gem)
    eta_rod = _interp_eta(n_rods, spacing_to_len=spacing_m / max(rod_len_m, 0.5))
    r_rods = r1 / max(n_rods * eta_rod, 1e-6)

    if n_rods < 2:
        return r1, eta_rod, 0.0, r_rods

    lt = (n_rods - 1) * spacing_m
    # Đường kính tương đương băng đồng 25x3mm (b/2 = 0.0125m) hoặc rãnh bọc GEM (0.25m)
    d_eq = 0.25 if use_gem else 0.0125
    r_strip_0 = (rho / (2.0 * math.pi * lt)) * math.log(max((2.0 * lt * lt) / max(d_eq * burial_depth_m, 1e-6), 2.0))
    eta_strip = _interp_table(_ETA_STRIP_MAP, n_rods, floor_val=0.40)
    r_strip = r_strip_0 / max(eta_strip, 1e-6)

    r_total = (r_rods * r_strip) / max(r_rods + r_strip, 1e-6)
    return r1, eta_rod, r_strip, r_total


def design_grounding_system(
    soil_resistivity_ohm_m: float = 80.0,
    main_phase_cable_mm2: float = 16.0,
    has_lightning_protection: bool = False,
    r_limit_ohm: float = 4.0,
    rod_length_m: float = 2.4,
    rod_diam_mm: float = 16.0,
    burial_depth_m: float = 0.8,
) -> GroundingResult:
    """Tính hệ thống tiếp địa đạt R_nd <= 4.0 Ohm (QCVN 12:2014 / TCVN 9385:2012) theo thang hội tụ 3 bậc."""
    rho = max(15.0, float(soil_resistivity_ohm_m))
    base_len = max(1.5, float(rod_length_m))
    d_m = max(0.012, float(rod_diam_mm) / 1000.0)
    depth = max(0.5, float(burial_depth_m))

    # Thang hội tụ: (chiều dài cọc, khoảng cách cọc, dùng GEM, dải số cọc)
    stages = [
        (base_len, round(2.0 * base_len, 2), False, range(3, 13)),
        (base_len, round(2.0 * base_len, 2), True, range(4, 15)),
        (round(2.0 * base_len, 2), round(2.0 * base_len, 2), True, range(4, 21)),
    ]

    chosen_len = base_len
    chosen_spacing = round(2.0 * base_len, 2)
    chosen_gem = False
    chosen_n = 3
    chosen_r1 = 0.0
    chosen_eta = 0.78
    chosen_r_strip = 0.0
    chosen_r_total = 999.0

    converged = False
    for st_len, st_sp, st_gem, n_range in stages:
        for n in n_range:
            r1, eta, r_st, r_tot = _calc_combined_resistance(
                rho=rho,
                n_rods=n,
                rod_len_m=st_len,
                rod_diam_m=d_m,
                spacing_m=st_sp,
                burial_depth_m=depth,
                use_gem=st_gem,
            )
            chosen_len, chosen_spacing, chosen_gem, chosen_n = st_len, st_sp, st_gem, n
            chosen_r1, chosen_eta, chosen_r_strip, chosen_r_total = r1, eta, r_st, r_tot
            if r_tot <= r_limit_ohm + 1e-6:
                converged = True
                break
        if converged:
            break

    r_group = round(chosen_r_total, 2)
    pe_mm2 = max(10.0, select_pe_conductor_mm2(main_phase_cable_mm2))

    spd_type = "Type 1+2 (Chống sét trực tiếp & lan truyền)" if has_lightning_protection else "Type 2 (Chống sét lan truyền)"
    spd_imax = 50 if has_lightning_protection else 40

    notes: List[str] = [
        f"Cọc tiếp địa đồng/thép mạ đồng D{int(rod_diam_mm)} dài {chosen_len:.1f}m ({'nối 2 cọc 2.4m' if chosen_len > base_len + 0.1 else 'cọc đơn'}), chôn sâu đỉnh cọc {depth:.1f}m, cách nhau ≥ {chosen_spacing:.1f}m.",
        f"Liên kết các cọc bằng băng đồng 25x3mm (hoặc cáp đồng trần M50) hàn hóa nhiệt (R_băng={chosen_r_strip:.2f} Ω mắc song song hệ cọc), có hộp kiểm tra điện trở nối đất.",
        "Đấu nối đẳng thế (MEB) vỏ tủ MSB, khung thang máy (nếu có), ống kim loại & chân bồn mái.",
    ]
    if chosen_gem:
        notes.append(
            f"Đất có điện trở suất cao (ρ={rho:.0f} Ω·m): đã áp dụng hóa chất giảm điện trở GEM (hố khoan D200mm & rãnh băng đồng 250mm) để đạt R_nd={r_group:.2f} Ω ≤ {r_limit_ohm:.1f} Ω."
        )
    if r_group > r_limit_ohm:
        notes.append(
            f"Điện trở suất đất đặc biệt cao (ρ={rho:.0f} Ω·m): cần khoan giếng tiếp địa sâu bổ sung và đo kiểm thực tế."
        )

    return GroundingResult(
        soil_resistivity_ohm_m=round(rho, 1),
        rod_length_m=round(chosen_len, 2),
        rod_diam_mm=round(rod_diam_mm, 1),
        rod_spacing_m=chosen_spacing,
        burial_depth_m=round(depth, 2),
        r_single_rod_ohm=round(chosen_r1, 2),
        num_rods=chosen_n,
        utilization_factor_eta=chosen_eta,
        r_ground_ohm=r_group,
        r_limit_ohm=round(r_limit_ohm, 2),
        grounding_ok=bool(r_group <= r_limit_ohm + 1e-6),
        earth_cable_mm2=pe_mm2,
        copper_strip_spec="Băng đồng 25x3 mm / Cáp đồng trần M50",
        lightning_required=bool(has_lightning_protection),
        lightning_r_limit_ohm=10.0,
        spd_type=spd_type,
        spd_imax_ka=spd_imax,
        use_gem_backfill=chosen_gem,
        r_strip_ohm=round(chosen_r_strip, 2),
        notes=notes,
    )
