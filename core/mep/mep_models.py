"""Mô hình dữ liệu thuần Python (SSOT) cho mô-đun Thiết kế MEP (Điện & Cấp thoát nước).

Tách biệt hoàn toàn khỏi chữ ký Kết cấu (struct_sig) và không phụ thuộc Streamlit.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List


@dataclass
class MEPRoomSpec:
    """Thông số công năng một phòng/khu vực trên mặt bằng tầng."""

    room_id: str
    story_index: int
    story_name: str
    room_type: str  # living | kitchen | bedroom | wc | stair_hall | balcony | rooftop | basement_garage | study
    label: str
    x0_m: float
    y0_m: float
    x1_m: float
    y1_m: float
    ceiling_h_m: float = 3.0
    has_ac: bool = False
    ac_btu: int = 0
    has_water_heater: bool = False
    has_induction_cooker: bool = False
    has_washing_machine: bool = False
    is_wet_zone: bool = False
    fixtures: Dict[str, int] = field(default_factory=dict)
    bay_key: str = ""
    electrical_devices: Dict[str, int] = field(default_factory=dict)
    custom_placements: List[Dict[str, Any]] = field(default_factory=list)

    @property
    def width_m(self) -> float:
        return round(max(0.5, self.x1_m - self.x0_m), 3)

    @property
    def length_m(self) -> float:
        return round(max(0.5, self.y1_m - self.y0_m), 3)

    @property
    def area_m2(self) -> float:
        return round(self.width_m * self.length_m, 2)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["width_m"] = self.width_m
        d["length_m"] = self.length_m
        d["area_m2"] = self.area_m2
        return d


@dataclass
class MEPRiserNode:
    """Nút kỹ thuật xương sống MEP (MSB, DB, Hộp gen nước, Bể ngầm, Bể tự hoại, Bồn mái, NLMT)."""

    node_type: str
    story_index: int
    x_m: float
    y_m: float
    z_m: float
    label: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class MEPProjectInput:
    """Đầu vào chuẩn hóa duy nhất cho toàn bộ lõi tính toán MEP."""

    project_name: str = "Nhà phố dân dụng"
    building_profile: str = "townhouse"  # townhouse (Đợt 73-76) | zamil (Đợt 77)
    source_mode: str = "standalone"  # standalone | from_structure
    width_m: float = 5.0
    length_m: float = 16.0
    num_stories: int = 4
    story_heights_m: List[float] = field(default_factory=lambda: [3.6, 3.3, 3.3, 3.0])
    has_basement: bool = False
    basement_depth_m: float = 2.6
    has_elevator: bool = False
    elevator_kw: float = 5.5
    occupants: int = 6
    voltage_mode: str = "auto"  # auto | 1P | 3P
    soil_resistivity_ohm_m: float = 80.0
    ambient_temp_c: float = 35.0
    has_lightning_protection: bool = False
    has_solar_water_heater: bool = True
    has_booster_pump: bool = True
    structural_beam_h_m: float = 0.40
    foundation_depth_m: float = 1.50
    grid_x_m: List[float] = field(default_factory=lambda: [0.0, 5.0])
    grid_y_m: List[float] = field(default_factory=lambda: [0.0, 4.0, 8.0, 12.0, 16.0])
    rooms: List[MEPRoomSpec] = field(default_factory=list)
    riser_nodes: List[MEPRiserNode] = field(default_factory=list)
    wall_segments: List[Dict[str, Any]] = field(default_factory=list)
    struct_sync_sig: str = ""
    socket_routing_mode: str = "ceiling"  # ceiling | floor
    struct_geometry: Dict[str, Any] = field(default_factory=dict)

    @property
    def total_floor_area_m2(self) -> float:
        if self.rooms:
            return round(sum(r.area_m2 for r in self.rooms), 2)
        base = round(self.width_m * self.length_m * self.num_stories, 2)
        if self.has_basement:
            base += round(self.width_m * self.length_m, 2)
        return round(base, 2)

    @property
    def total_height_m(self) -> float:
        return round(sum(float(h) for h in self.story_heights_m), 2)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "project_name": self.project_name,
            "building_profile": self.building_profile,
            "source_mode": self.source_mode,
            "width_m": self.width_m,
            "length_m": self.length_m,
            "num_stories": self.num_stories,
            "story_heights_m": list(self.story_heights_m),
            "has_basement": self.has_basement,
            "basement_depth_m": self.basement_depth_m,
            "has_elevator": self.has_elevator,
            "elevator_kw": self.elevator_kw,
            "occupants": self.occupants,
            "voltage_mode": self.voltage_mode,
            "soil_resistivity_ohm_m": self.soil_resistivity_ohm_m,
            "ambient_temp_c": self.ambient_temp_c,
            "has_lightning_protection": self.has_lightning_protection,
            "has_solar_water_heater": self.has_solar_water_heater,
            "has_booster_pump": self.has_booster_pump,
            "structural_beam_h_m": self.structural_beam_h_m,
            "foundation_depth_m": self.foundation_depth_m,
            "grid_x_m": list(self.grid_x_m),
            "grid_y_m": list(self.grid_y_m),
            "total_floor_area_m2": self.total_floor_area_m2,
            "total_height_m": self.total_height_m,
            "rooms": [r.to_dict() for r in self.rooms],
            "riser_nodes": [n.to_dict() for n in self.riser_nodes],
            "wall_segments": list(self.wall_segments),
            "struct_sync_sig": self.struct_sync_sig,
            "socket_routing_mode": self.socket_routing_mode,
            "struct_geometry": self.struct_geometry,
        }


@dataclass
class LightFixturePoint:
    fixture_id: str
    room_id: str
    story_index: int
    x_m: float
    y_m: float
    fixture_type: str
    power_w: float
    lumen_lm: float
    circuit_id: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SwitchPoint:
    switch_id: str
    room_id: str
    story_index: int
    x_m: float
    y_m: float
    switch_type: str  # 1_chieu | dao_chieu | 2_gang
    mount_h_m: float = 1.20
    controls_circuit_id: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SocketPoint:
    socket_id: str
    room_id: str
    story_index: int
    x_m: float
    y_m: float
    mount_h_m: float
    socket_type: str  # doi_thuong | chong_am | ac_20A | bep_tu | binh_nong_lanh | may_giat
    circuit_id: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RoomLightingResult:
    room_id: str
    story_index: int
    story_name: str
    room_type: str
    label: str
    area_m2: float
    target_lux: float
    achieved_lux: float
    luminaire_name: str
    power_per_unit_w: float
    lumen_per_unit: float
    n_rows: int
    n_cols: int
    num_fixtures: int
    total_power_w: float
    power_density_w_m2: float
    room_index_ri: float
    uf: float
    mf: float
    compliant: bool
    fixtures: List[LightFixturePoint] = field(default_factory=list)
    switches: List[SwitchPoint] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["fixtures"] = [f.to_dict() for f in self.fixtures]
        d["switches"] = [s.to_dict() for s in self.switches]
        return d


@dataclass
class ElectricalCircuit:
    circuit_id: str
    panel_id: str
    story_index: int
    story_name: str
    category: str  # lighting | socket_general | socket_wet | ac | kitchen_cooker | water_heater | laundry | pump | elevator | spare
    description: str
    phase: str  # L1 | L2 | L3 | 3P
    p_installed_kw: float
    demand_factor_ks: float
    p_calc_kw: float
    cos_phi: float
    voltage_v: float
    ib_a: float
    breaker_type: str  # MCB | RCBO | MCCB
    poles: str  # 1P+N | 2P | 3P | 4P
    in_a: int
    rcd_ma: int
    cable_spec: str
    cable_phase_mm2: float
    cable_pe_mm2: float
    iz_a: float
    conduit_mm: int
    length_m: float
    delta_u_pct: float
    delta_u_limit_pct: float
    total_delta_u_pct: float
    total_delta_u_limit_pct: float
    coord_ok: bool
    vdrop_ok: bool
    qcvn12_ok: bool
    rcbo_required: bool
    rcbo_ok: bool
    overall_ok: bool
    sockets: List[SocketPoint] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["sockets"] = [s.to_dict() for s in self.sockets]
        return d


@dataclass
class PanelBoardResult:
    panel_id: str
    story_index: int
    story_name: str
    is_msb: bool
    x_m: float
    y_m: float
    phase_mode: str  # 1P | 3P
    p_installed_kw: float
    ks_panel: float
    p_calc_kw: float
    cos_phi: float
    ib_a: float
    main_breaker_type: str
    main_poles: str
    main_in_a: int
    main_rcd_ma: int
    has_spd: bool
    spd_spec: str
    feeder_cable_spec: str
    feeder_phase_mm2: float
    feeder_pe_mm2: float
    feeder_iz_a: float
    feeder_conduit_mm: int
    feeder_length_m: float
    feeder_delta_u_pct: float
    phase_loads_kw: Dict[str, float] = field(default_factory=dict)
    phase_imbalance_pct: float = 0.0
    phase_balance_ok: bool = True
    circuits: List[ElectricalCircuit] = field(default_factory=list)
    overall_ok: bool = True

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["circuits"] = [c.to_dict() for c in self.circuits]
        return d


@dataclass
class GroundingResult:
    soil_resistivity_ohm_m: float
    rod_length_m: float
    rod_diam_mm: float
    rod_spacing_m: float
    burial_depth_m: float
    r_single_rod_ohm: float
    num_rods: int
    utilization_factor_eta: float
    r_ground_ohm: float
    r_limit_ohm: float
    grounding_ok: bool
    earth_cable_mm2: float
    copper_strip_spec: str
    lightning_required: bool
    lightning_r_limit_ohm: float
    spd_type: str
    spd_imax_ka: int
    use_gem_backfill: bool = False
    r_strip_ohm: float = 0.0
    notes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class MEPElectricalSummary:
    phase_mode: str
    total_p_installed_kw: float
    total_p_calc_kw: float
    global_ks: float
    total_ib_a: float
    msb_panel: PanelBoardResult
    db_panels: List[PanelBoardResult]
    lighting_results: List[RoomLightingResult]
    grounding: GroundingResult
    phase_loads_kw: Dict[str, float]
    phase_imbalance_pct: float
    max_total_vdrop_lighting_pct: float
    max_total_vdrop_power_pct: float
    total_fixtures: int
    total_sockets: int
    total_switches: int
    qa_checks: List[Dict[str, Any]]
    overall_ok: bool

    def to_dict(self) -> Dict[str, Any]:
        return {
            "phase_mode": self.phase_mode,
            "total_p_installed_kw": self.total_p_installed_kw,
            "total_p_calc_kw": self.total_p_calc_kw,
            "global_ks": self.global_ks,
            "total_ib_a": self.total_ib_a,
            "msb_panel": self.msb_panel.to_dict(),
            "db_panels": [p.to_dict() for p in self.db_panels],
            "lighting_results": [r.to_dict() for r in self.lighting_results],
            "grounding": self.grounding.to_dict(),
            "phase_loads_kw": dict(self.phase_loads_kw),
            "phase_imbalance_pct": self.phase_imbalance_pct,
            "max_total_vdrop_lighting_pct": self.max_total_vdrop_lighting_pct,
            "max_total_vdrop_power_pct": self.max_total_vdrop_power_pct,
            "total_fixtures": self.total_fixtures,
            "total_sockets": self.total_sockets,
            "total_switches": self.total_switches,
            "qa_checks": list(self.qa_checks),
            "overall_ok": self.overall_ok,
        }
