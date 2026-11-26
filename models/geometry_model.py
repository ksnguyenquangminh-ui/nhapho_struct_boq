"""Dataclass định nghĩa hình học các cấu kiện kết cấu nhà phố."""

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List


@dataclass
class SlabPanel:
    id: str
    story_name: str
    lx_m: float
    ly_m: float
    thickness_mm: int = 120
    usage: str = "A1_PHONG_O"
    edge_condition: str = "4_ngam"  # 4_khop | 4_ngam | 3_ngam_1_khop | cong_xon


@dataclass
class BeamElement:
    id: str
    story_name: str
    span_m: float
    width_mm: int = 200
    height_mm: int = 400
    wall_height_m: float = 0.0
    wall_thickness_mm: int = 100


@dataclass
class ColumnElement:
    id: str
    story_name: str
    b_mm: int = 200
    h_mm: int = 300
    height_m: float = 3.4
    tributary_area_m2: float = 12.0


@dataclass
class BuildingGeometry:
    slabs: List[SlabPanel] = field(default_factory=list)
    beams: List[BeamElement] = field(default_factory=list)
    columns: List[ColumnElement] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BuildingGeometry":
        return cls(
            slabs=[SlabPanel(**x) for x in data.get("slabs", [])],
            beams=[BeamElement(**x) for x in data.get("beams", [])],
            columns=[ColumnElement(**x) for x in data.get("columns", [])],
        )