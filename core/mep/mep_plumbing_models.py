"""Mô hình dữ liệu thuần Python cho Hệ thống Cấp thoát nước, Bể tự hoại, BOQ & Kết quả MEP tổng hợp."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List

from core.mep.mep_models import MEPElectricalSummary, MEPProjectInput


@dataclass
class WaterPipeSegment:
    segment_id: str
    system: str  # cold | hot | pump_rising
    story_index: int
    label: str
    fixture_units_n: float
    flow_l_s: float
    dn_mm: int
    inner_d_mm: float
    ppr_pn: str  # PN16 | PN20
    velocity_m_s: float
    length_m: float
    head_loss_m: float
    velocity_ok: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TankSpec:
    tank_type: str  # underground | roof | solar_heater
    volume_l: int
    volume_m3: float
    length_m: float
    width_m: float
    height_m: float
    material_spec: str
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PumpSpec:
    pump_type: str  # transfer_pump | booster_pump
    required: bool
    flow_m3_h: float
    head_m: float
    power_kw: float
    model_spec: str
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class WaterSupplyResult:
    occupants: int
    daily_demand_l_per_person: float
    daily_demand_m3: float
    total_fixture_units_n: float
    peak_flow_l_s: float
    underground_tank: TankSpec
    roof_tank: TankSpec
    solar_heater: TankSpec
    transfer_pump: PumpSpec
    booster_pump: PumpSpec
    top_floor_static_head_m: float
    top_floor_free_head_m: float
    min_free_head_m: float
    pressure_ok: bool
    pipes: List[WaterPipeSegment] = field(default_factory=list)
    qa_checks: List[Dict[str, Any]] = field(default_factory=list)
    overall_ok: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "occupants": self.occupants,
            "daily_demand_l_per_person": self.daily_demand_l_per_person,
            "daily_demand_m3": self.daily_demand_m3,
            "total_fixture_units_n": self.total_fixture_units_n,
            "peak_flow_l_s": self.peak_flow_l_s,
            "underground_tank": self.underground_tank.to_dict(),
            "roof_tank": self.roof_tank.to_dict(),
            "solar_heater": self.solar_heater.to_dict(),
            "transfer_pump": self.transfer_pump.to_dict(),
            "booster_pump": self.booster_pump.to_dict(),
            "top_floor_static_head_m": self.top_floor_static_head_m,
            "top_floor_free_head_m": self.top_floor_free_head_m,
            "min_free_head_m": self.min_free_head_m,
            "pressure_ok": self.pressure_ok,
            "pipes": [p.to_dict() for p in self.pipes],
            "qa_checks": list(self.qa_checks),
            "overall_ok": self.overall_ok,
        }


@dataclass
class DrainPipeSegment:
    pipe_id: str
    system: str  # black | grey | vent | storm
    story_index: int
    orientation: str  # vertical | horizontal
    label: str
    flow_l_s: float
    dn_mm: int
    inner_d_mm: float
    slope_pct: float
    fill_ratio_hd: float
    velocity_m_s: float
    length_m: float
    fill_ok: bool
    self_cleaning_ok: bool
    overall_ok: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SepticTankResult:
    occupants: int
    retention_days: float
    sludge_years: float
    volume_useful_m3: float
    length_m: float
    width_m: float
    water_depth_m: float
    freeboard_m: float
    total_depth_m: float
    chamber_lengths_m: List[float]
    inlet_dn_mm: int
    outlet_dn_mm: int
    vent_dn_mm: int
    wall_thickness_mm: int
    clash_detected: bool
    foundation_clash_warning: str
    overall_ok: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class DrainageResult:
    total_black_flow_l_s: float
    total_grey_flow_l_s: float
    storm_rainfall_l_s_ha: float
    roof_area_m2: float
    storm_flow_l_s: float
    num_storm_risers: int
    storm_riser_dn_mm: int
    vent_riser_dn_mm: int
    grease_trap_l: int
    septic_tank: SepticTankResult
    pipes: List[DrainPipeSegment] = field(default_factory=list)
    qa_checks: List[Dict[str, Any]] = field(default_factory=list)
    overall_ok: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_black_flow_l_s": self.total_black_flow_l_s,
            "total_grey_flow_l_s": self.total_grey_flow_l_s,
            "storm_rainfall_l_s_ha": self.storm_rainfall_l_s_ha,
            "roof_area_m2": self.roof_area_m2,
            "storm_flow_l_s": self.storm_flow_l_s,
            "num_storm_risers": self.num_storm_risers,
            "storm_riser_dn_mm": self.storm_riser_dn_mm,
            "vent_riser_dn_mm": self.vent_riser_dn_mm,
            "grease_trap_l": self.grease_trap_l,
            "septic_tank": self.septic_tank.to_dict(),
            "pipes": [p.to_dict() for p in self.pipes],
            "qa_checks": list(self.qa_checks),
            "overall_ok": self.overall_ok,
        }


@dataclass
class MEPBOQItem:
    stt: int
    group: str
    key: str
    item: str
    spec: str
    unit: str
    quantity: float
    unit_price_vnd: int
    total_vnd: int
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class MEPBOQResult:
    items: List[MEPBOQItem]
    subtotal_electrical_vnd: int
    subtotal_grounding_vnd: int
    subtotal_water_supply_vnd: int
    subtotal_drainage_vnd: int
    total_mep_vnd: int
    cost_per_m2_vnd: int
    summary_metrics: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "items": [it.to_dict() for it in self.items],
            "subtotal_electrical_vnd": self.subtotal_electrical_vnd,
            "subtotal_grounding_vnd": self.subtotal_grounding_vnd,
            "subtotal_water_supply_vnd": self.subtotal_water_supply_vnd,
            "subtotal_drainage_vnd": self.subtotal_drainage_vnd,
            "total_mep_vnd": self.total_mep_vnd,
            "cost_per_m2_vnd": self.cost_per_m2_vnd,
            "summary_metrics": dict(self.summary_metrics),
        }


@dataclass
class MEPFullDesignResult:
    mep_input: MEPProjectInput
    electrical: MEPElectricalSummary
    water_supply: WaterSupplyResult
    drainage: DrainageResult
    boq: MEPBOQResult
    qa_checks: List[Dict[str, Any]]
    pass_count: int
    total_count: int
    can_release: bool
    overall_ok: bool

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mep_input": self.mep_input.to_dict(),
            "electrical": self.electrical.to_dict(),
            "water_supply": self.water_supply.to_dict(),
            "drainage": self.drainage.to_dict(),
            "boq": self.boq.to_dict(),
            "qa_checks": list(self.qa_checks),
            "pass_count": self.pass_count,
            "total_count": self.total_count,
            "can_release": self.can_release,
            "overall_ok": self.overall_ok,
        }
