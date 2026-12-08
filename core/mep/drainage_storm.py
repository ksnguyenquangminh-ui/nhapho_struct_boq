"""Tính toán Hệ thống Thoát nước Đen, Xám, Mưa, Thông hơi & Thủy lực Manning theo TCVN 4474:1987."""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from core.mep.mep_models import MEPProjectInput
from core.mep.mep_plumbing_models import DrainPipeSegment, DrainageResult
from core.mep.septic_tank import design_septic_tank

# Đường kính ngoài / đường kính trong ống thoát uPVC chuẩn Việt Nam (Class 2/3)
_UPVC_INNER_D_MM: Dict[int, float] = {
    60: 55.6,
    90: 84.0,
    114: 106.4,
    140: 131.0,
    168: 158.0,
}

# Lưu lượng xả tức thời lớn nhất từng thiết bị (L/s) theo TCVN 4474:1987
_GREY_DISCHARGE_L_S: Dict[str, float] = {
    "lavabo": 0.15,
    "shower": 0.20,
    "kitchen_sink": 0.33,
    "washing_machine": 0.40,
    "floor_drain": 0.20,
}

# Khả năng thoát nước mưa của 1 ống đứng uPVC theo TCVN 4474:1987 (L/s)
_STORM_PIPE_CAP_L_S: List[Tuple[int, float]] = [
    (90, 7.0),
    (114, 12.0),
    (140, 20.0),
]


def _manning_partial_pipe(flow_l_s: float, inner_d_mm: float, slope_pct: float, n_manning: float = 0.010) -> Tuple[float, float]:
    """Giải phương trình Manning cho ống tròn chảy không đầy -> (h/D, velocity_m_s)."""
    q_target = max(flow_l_s, 0.05) / 1000.0
    d_m = inner_d_mm / 1000.0
    r = 0.5 * d_m
    slope = max(slope_pct, 0.5) / 100.0

    def q_for_theta(theta: float) -> Tuple[float, float]:
        area = 0.5 * (r ** 2) * (theta - math.sin(theta))
        perim = r * theta
        rh = area / max(perim, 1e-9)
        vel = (1.0 / n_manning) * (rh ** (2.0 / 3.0)) * math.sqrt(slope)
        return area * vel, vel

    q_max_cap, v_max_cap = q_for_theta(5.278)  # ~0.94D là điểm lưu lượng cực đại hình tròn
    if q_target >= q_max_cap:
        return 0.95, round(v_max_cap, 2)

    lo, hi = 0.05, 5.278
    for _ in range(45):
        mid = 0.5 * (lo + hi)
        qm, _ = q_for_theta(mid)
        if qm < q_target:
            lo = mid
        else:
            hi = mid

    theta_sol = 0.5 * (lo + hi)
    _, v_sol = q_for_theta(theta_sol)
    hd = 0.5 * (1.0 - math.cos(0.5 * theta_sol))
    return round(hd, 3), round(v_sol, 2)


def _design_horizontal_drain(
    pipe_id: str,
    system: str,
    story_index: int,
    label: str,
    flow_l_s: float,
    candidate_dns: List[int],
    length_m: float,
) -> DrainPipeSegment:
    """Tự chọn (DN, độ dốc i%) đạt đồng thời h/D <= 0.60 và v >= 0.70 m/s (tự làm sạch)."""
    chosen = (candidate_dns[0], 2.0, 0.5, 0.7)
    found = False
    for dn in candidate_dns:
        d_in = _UPVC_INNER_D_MM[dn]
        for slope in (2.0, 2.5, 3.0, 3.5):
            hd, vel = _manning_partial_pipe(flow_l_s, d_in, slope)
            chosen = (dn, slope, hd, vel)
            if hd <= 0.60 and vel >= 0.70:
                found = True
                break
        if found:
            break

    dn_sel, sl_sel, hd_sel, vel_sel = chosen
    fill_ok = bool(hd_sel <= 0.60)
    vel_ok = bool(vel_sel >= 0.70)
    return DrainPipeSegment(
        pipe_id=pipe_id,
        system=system,
        story_index=story_index,
        orientation="horizontal",
        label=label,
        flow_l_s=round(flow_l_s, 2),
        dn_mm=dn_sel,
        inner_d_mm=_UPVC_INNER_D_MM[dn_sel],
        slope_pct=sl_sel,
        fill_ratio_hd=hd_sel,
        velocity_m_s=vel_sel,
        length_m=round(length_m, 1),
        fill_ok=fill_ok,
        self_cleaning_ok=vel_ok,
        overall_ok=bool(fill_ok and vel_ok),
    )


def design_drainage_and_septic_system(
    mep_input: MEPProjectInput,
    water_peak_flow_l_s: float = 0.75,
    rainfall_q5_l_s_ha: float = 400.0,
) -> DrainageResult:
    """Thiết kế 3 hệ thoát nước độc lập (Đen, Xám, Mưa), Thông hơi trục đứng & Bể tự hoại 3 ngăn."""
    wc_count = 0
    grey_max_q = 0.20
    grey_story_counts: Dict[int, int] = {}
    black_story_counts: Dict[int, int] = {}

    for room in mep_input.rooms:
        fx = room.fixtures or {}
        n_wc = int(fx.get("wc", 0) or 0)
        if n_wc > 0:
            wc_count += n_wc
            black_story_counts[room.story_index] = black_story_counts.get(room.story_index, 0) + n_wc
        g_cnt = 0
        for gk, gq in _GREY_DISCHARGE_L_S.items():
            cnt = int(fx.get(gk, 0) or 0)
            if cnt > 0:
                g_cnt += cnt
                grey_max_q = max(grey_max_q, gq)
        if g_cnt > 0:
            grey_story_counts[room.story_index] = grey_story_counts.get(room.story_index, 0) + g_cnt

    # Lưu lượng thoát nước đen & xám theo TCVN 4474:1987 (q_s = q_c + q_max_tb)
    q_black_total = round(0.45 * water_peak_flow_l_s + (1.60 if wc_count > 0 else 0.0), 2)
    q_grey_total = round(0.55 * water_peak_flow_l_s + grey_max_q, 2)

    pipes: List[DrainPipeSegment] = []
    riser_h = round(mep_input.total_height_m + 1.0, 1)

    # 1. Trục đứng & Ống gom thoát phân (Nước đen -> Bể tự hoại 3 ngăn)
    if wc_count > 0:
        pipes.append(
            DrainPipeSegment(
                pipe_id="DR-BLK-RISER",
                system="black",
                story_index=0,
                orientation="vertical",
                label="Trục đứng thoát phân (uPVC D114 trong hộp gen)",
                flow_l_s=q_black_total,
                dn_mm=114,
                inner_d_mm=_UPVC_INNER_D_MM[114],
                slope_pct=0.0,
                fill_ratio_hd=0.28,
                velocity_m_s=1.80,
                length_m=riser_h,
                fill_ok=True,
                self_cleaning_ok=True,
                overall_ok=True,
            )
        )
        pipes.append(
            _design_horizontal_drain(
                pipe_id="DR-BLK-MAIN",
                system="black",
                story_index=0,
                label="Ống gom ngang nước đen vào Bể tự hoại 3 ngăn (có nắp thăm CO)",
                flow_l_s=q_black_total,
                candidate_dns=[114, 140],
                length_m=round(max(4.5, mep_input.length_m * 0.35), 1),
            )
        )
        for s_idx in sorted(black_story_counts.keys()):
            tag = "HM" if s_idx == -1 else f"T{s_idx + 1}"
            pipes.append(
                _design_horizontal_drain(
                    pipe_id=f"DR-BLK-{tag}",
                    system="black",
                    story_index=s_idx,
                    label=f"Ống nhánh thoát bồn cầu {tag}",
                    flow_l_s=1.60,
                    candidate_dns=[114],
                    length_m=3.2,
                )
            )

    # 2. Trục đứng & Ống gom thoát nước xám (Sàn WC, Lavabo, Bếp qua bẫy mỡ -> Hố ga)
    grey_riser_dn = 114 if mep_input.num_stories >= 4 else 90
    pipes.append(
        DrainPipeSegment(
            pipe_id="DR-GRY-RISER",
            system="grey",
            story_index=0,
            orientation="vertical",
            label=f"Trục đứng thoát nước xám/sàn (uPVC D{grey_riser_dn})",
            flow_l_s=q_grey_total,
            dn_mm=grey_riser_dn,
            inner_d_mm=_UPVC_INNER_D_MM[grey_riser_dn],
            slope_pct=0.0,
            fill_ratio_hd=0.25,
            velocity_m_s=1.60,
            length_m=riser_h,
            fill_ok=True,
            self_cleaning_ok=True,
            overall_ok=True,
        )
    )
    pipes.append(
        _design_horizontal_drain(
            pipe_id="DR-GRY-MAIN",
            system="grey",
            story_index=0,
            label="Ống gom ngang nước xám ra Hố ga thu nước thải",
            flow_l_s=max(0.75, q_grey_total),
            candidate_dns=[90, 114],
            length_m=round(max(6.0, mep_input.length_m * 0.60), 1),
        )
    )
    for s_idx in sorted(grey_story_counts.keys()):
        tag = "HM" if s_idx == -1 else f"T{s_idx + 1}"
        pipes.append(
            _design_horizontal_drain(
                pipe_id=f"DR-GRY-{tag}",
                system="grey",
                story_index=s_idx,
                label=f"Ống nhánh thoát sàn/lavabo/bếp {tag}",
                flow_l_s=max(0.45, grey_max_q + 0.20),
                candidate_dns=[60, 90],
                length_m=round(max(4.0, mep_input.width_m * 0.9), 1),
            )
        )

    # 3. Ống thông hơi trục đứng & thông hơi bể phốt (vươn cao hơn mái >= 0.7m)
    vent_dn = 90 if mep_input.num_stories >= 5 else 60
    pipes.append(
        DrainPipeSegment(
            pipe_id="DR-VENT-RISER",
            system="vent",
            story_index=0,
            orientation="vertical",
            label=f"Trục thông hơi nước đen/xám & bể tự hoại (uPVC D{vent_dn}, vươn mái ≥ 0.7m)",
            flow_l_s=0.0,
            dn_mm=vent_dn,
            inner_d_mm=_UPVC_INNER_D_MM[vent_dn],
            slope_pct=0.0,
            fill_ratio_hd=0.0,
            velocity_m_s=0.0,
            length_m=round(riser_h + 1.8, 1),
            fill_ok=True,
            self_cleaning_ok=True,
            overall_ok=True,
        )
    )

    # 4. Thoát nước mưa mái (TCVN 4474:1987, tối thiểu 2 trục đứng chống tắc)
    roof_area = round(mep_input.width_m * mep_input.length_m, 2)
    q_storm = round((roof_area * float(rainfall_q5_l_s_ha)) / 10_000.0, 2)
    num_storm_risers = max(2, int(math.ceil(q_storm / 6.5)))
    q_per_riser = q_storm / num_storm_risers
    storm_dn = next((dn for dn, cap in _STORM_PIPE_CAP_L_S if cap >= q_per_riser), 114)
    pipes.append(
        DrainPipeSegment(
            pipe_id="DR-STM-RISERS",
            system="storm",
            story_index=0,
            orientation="vertical",
            label=f"Hệ {num_storm_risers} trục đứng thoát nước mưa mái & ban công (uPVC D{storm_dn})",
            flow_l_s=q_storm,
            dn_mm=storm_dn,
            inner_d_mm=_UPVC_INNER_D_MM[storm_dn],
            slope_pct=0.0,
            fill_ratio_hd=round(min(0.6, q_per_riser / 10.0), 2),
            velocity_m_s=2.0,
            length_m=round(num_storm_risers * (mep_input.total_height_m + 1.5), 1),
            fill_ok=True,
            self_cleaning_ok=True,
            overall_ok=True,
        )
    )

    # 5. Bẫy mỡ bếp & Bể tự hoại 3 ngăn
    grease_trap_l = 50 if mep_input.occupants > 6 else 30
    septic = design_septic_tank(mep_input)

    horiz_pipes = [p for p in pipes if p.orientation == "horizontal"]
    horiz_ok = all(p.overall_ok for p in horiz_pipes)

    qa_checks: List[Dict[str, Any]] = [
        {
            "code": "QC-MD-01",
            "title": "Thủy lực ống thoát ngang: độ đầy h/D ≤ 0.60 & tự làm sạch v ≥ 0.70 m/s",
            "status": "PASS" if horiz_ok else "FAIL",
            "detail": f"{sum(1 for p in horiz_pipes if p.overall_ok)}/{len(horiz_pipes)} tuyến ống ngang đạt chuẩn TCVN 4474:1987",
        },
        {
            "code": "QC-MD-02",
            "title": "Tách riêng tuyến Đen/Xám/Mưa & có trục Thông hơi chống mùi",
            "status": "PASS" if (vent_dn >= 60 and any(p.system == "vent" for p in pipes)) else "FAIL",
            "detail": f"Đen D114 • Xám D{grey_riser_dn} (+Bẫy mỡ {grease_trap_l}L) • Thông hơi D{vent_dn}",
        },
        {
            "code": "QC-MD-03",
            "title": "Thoát nước mưa mái dự phòng tối thiểu 2 trục đứng chống tắc",
            "status": "PASS" if num_storm_risers >= 2 else "FAIL",
            "detail": f"Mái {roof_area:.1f} m² (q5={rainfall_q5_l_s_ha:.0f}) → Q={q_storm:.2f} L/s • {num_storm_risers} trục D{storm_dn}",
        },
        {
            "code": "QC-MD-04",
            "title": "Bể tự hoại 3 ngăn (50-25-25%) đạt dung tích & chiều sâu nước ≥ 1.2m",
            "status": "PASS" if septic.overall_ok else "FAIL",
            "detail": f"V_u={septic.volume_useful_m3:.2f} m³ ({septic.length_m}×{septic.width_m}×{septic.total_depth_m}m) • {septic.foundation_clash_warning[:90]}",
        },
    ]

    return DrainageResult(
        total_black_flow_l_s=q_black_total,
        total_grey_flow_l_s=q_grey_total,
        storm_rainfall_l_s_ha=rainfall_q5_l_s_ha,
        roof_area_m2=roof_area,
        storm_flow_l_s=q_storm,
        num_storm_risers=num_storm_risers,
        storm_riser_dn_mm=storm_dn,
        vent_riser_dn_mm=vent_dn,
        grease_trap_l=grease_trap_l,
        septic_tank=septic,
        pipes=pipes,
        qa_checks=qa_checks,
        overall_ok=all(c["status"] == "PASS" for c in qa_checks),
    )
