"""Điều phối trọn gói Thiết kế MEP (Điện + Cấp nước + Thoát nước + BOQ) & Tổng hợp 14 cổng QA/QC."""

from __future__ import annotations

from typing import Any, Dict, Optional

from core.mep.drainage_storm import design_drainage_and_septic_system
from core.mep.electrical_load_panel import design_electrical_system
from core.mep.mep_boq import build_mep_boq
from core.mep.mep_models import MEPProjectInput
from core.mep.mep_plumbing_models import MEPFullDesignResult
from core.mep.water_supply import design_water_supply_system


def run_full_mep_design(
    mep_input: MEPProjectInput,
    unit_price_overrides: Optional[Dict[str, float]] = None,
) -> MEPFullDesignResult:
    """Chạy đồng bộ 1 chạm: Điện -> Cấp nước -> Thoát nước & Bể phốt -> BOQ -> 14 cổng QA/QC."""
    electrical = design_electrical_system(mep_input)
    water = design_water_supply_system(mep_input)
    drainage = design_drainage_and_septic_system(mep_input, water_peak_flow_l_s=water.peak_flow_l_s)
    boq = build_mep_boq(
        mep_input=mep_input,
        electrical=electrical,
        water_supply=water,
        drainage=drainage,
        unit_price_overrides=unit_price_overrides,
    )

    all_qa = list(electrical.qa_checks) + list(water.qa_checks) + list(drainage.qa_checks)
    pass_cnt = sum(1 for c in all_qa if str(c.get("status", "")).upper() == "PASS")
    tot_cnt = len(all_qa)
    all_ok = bool(pass_cnt == tot_cnt and tot_cnt > 0)

    return MEPFullDesignResult(
        mep_input=mep_input,
        electrical=electrical,
        water_supply=water,
        drainage=drainage,
        boq=boq,
        qa_checks=all_qa,
        pass_count=pass_cnt,
        total_count=tot_cnt,
        can_release=all_ok,
        overall_ok=all_ok,
    )


def summarize_mep_kpi(full_res: MEPFullDesignResult) -> Dict[str, Any]:
    """Chuẩn hóa bảng chỉ số KPI MEP phục vụ giao diện, báo cáo Word/PDF và so sánh chi phí tổng."""
    return {
        "branch": "mep",
        "branch_label": "Hệ thống MEP (Điện & Cấp thoát nước)",
        "project_name": full_res.mep_input.project_name,
        "floor_area_m2": full_res.mep_input.total_floor_area_m2,
        "phase_mode": full_res.electrical.phase_mode,
        "p_calc_kw": full_res.electrical.total_p_calc_kw,
        "msb_in_a": full_res.electrical.msb_panel.main_in_a,
        "phase_imbalance_pct": full_res.electrical.phase_imbalance_pct,
        "r_ground_ohm": full_res.electrical.grounding.r_ground_ohm,
        "daily_water_m3": full_res.water_supply.daily_demand_m3,
        "roof_tank_l": full_res.water_supply.roof_tank.volume_l,
        "septic_tank_m3": full_res.drainage.septic_tank.volume_useful_m3,
        "total_mep_vnd": full_res.boq.total_mep_vnd,
        "cost_per_m2_vnd": full_res.boq.cost_per_m2_vnd,
        "qa_pass_count": full_res.pass_count,
        "qa_total_count": full_res.total_count,
        "can_release": full_res.can_release,
    }
