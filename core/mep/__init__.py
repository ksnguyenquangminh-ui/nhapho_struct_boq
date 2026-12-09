"""Gói lõi Thiết kế MEP (Điện & Cấp thoát nước) thuần Python — không phụ thuộc Streamlit."""

from core.mep.drainage_storm import design_drainage_and_septic_system
from core.mep.electrical_grounding import design_grounding_system, select_pe_conductor_mm2
from core.mep.electrical_lighting import design_building_lighting, design_room_lighting
from core.mep.electrical_load_panel import design_electrical_system
from core.mep.mep_boq import MEP_DEFAULT_UNIT_PRICES, build_mep_boq
from core.mep.mep_models import (
    ElectricalCircuit,
    GroundingResult,
    LightFixturePoint,
    MEPElectricalSummary,
    MEPProjectInput,
    MEPRiserNode,
    MEPRoomSpec,
    PanelBoardResult,
    RoomLightingResult,
    SocketPoint,
    SwitchPoint,
)
from core.mep.mep_plumbing_models import (
    DrainPipeSegment,
    DrainageResult,
    MEPBOQItem,
    MEPBOQResult,
    MEPFullDesignResult,
    PumpSpec,
    SepticTankResult,
    TankSpec,
    WaterPipeSegment,
    WaterSupplyResult,
)
from core.mep.mep_qaqc import run_full_mep_design, summarize_mep_kpi
from core.mep.septic_tank import design_septic_tank
from core.mep.space_layout import build_mep_input_from_project, build_mep_input_standalone
from core.mep.water_supply import design_water_supply_system

from core.mep.space_layout import compute_structure_mep_sync_sig, smart_sync_mep_input_from_project

__all__ = [
    "DrainPipeSegment",
    "DrainageResult",
    "ElectricalCircuit",
    "GroundingResult",
    "LightFixturePoint",
    "MEPBOQItem",
    "MEPBOQResult",
    "MEPElectricalSummary",
    "MEPFullDesignResult",
    "MEPProjectInput",
    "MEPRiserNode",
    "MEPRoomSpec",
    "MEP_DEFAULT_UNIT_PRICES",
    "PanelBoardResult",
    "PumpSpec",
    "RoomLightingResult",
    "SepticTankResult",
    "SocketPoint",
    "SwitchPoint",
    "TankSpec",
    "WaterPipeSegment",
    "WaterSupplyResult",
    "build_mep_boq",
    "build_mep_input_from_project",
    "build_mep_input_standalone",
    "compute_structure_mep_sync_sig",
    "smart_sync_mep_input_from_project",
    "design_building_lighting",
    "design_drainage_and_septic_system",
    "design_electrical_system",
    "design_grounding_system",
    "design_room_lighting",
    "design_septic_tank",
    "design_water_supply_system",
    "run_full_mep_design",
    "select_pe_conductor_mm2",
    "summarize_mep_kpi",
]
