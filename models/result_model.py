"""Dataclass lưu kết quả phân tích nội lực, thiết kế thép, tùy chọn cốt thép người dùng và tổng hợp BOQ."""

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List


@dataclass
class BOQSummary:
    total_earthwork_m3: float = 0.0
    total_lean_concrete_m3: float = 0.0
    total_concrete_m3: float = 0.0
    total_formwork_m2: float = 0.0
    total_rebar_kg: float = 0.0
    rebar_by_diameter_kg: Dict[str, float] = field(default_factory=dict)


@dataclass
class ProjectResults:
    slab_results: List[Dict[str, Any]] = field(default_factory=list)
    beam_results: List[Dict[str, Any]] = field(default_factory=list)
    column_results: List[Dict[str, Any]] = field(default_factory=list)
    foundation_results: List[Dict[str, Any]] = field(default_factory=list)
    stair_results: List[Dict[str, Any]] = field(default_factory=list)
    aux_results: List[Dict[str, Any]] = field(default_factory=list)
    neck_column_results: List[Dict[str, Any]] = field(default_factory=list)
    tie_beam_results: List[Dict[str, Any]] = field(default_factory=list)
    rebar_overrides: Dict[str, Any] = field(default_factory=dict)
    boq_summary: BOQSummary = field(default_factory=BOQSummary)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ProjectResults":
        boq_data = data.get("boq_summary", {})
        return cls(
            slab_results=data.get("slab_results", []),
            beam_results=data.get("beam_results", []),
            column_results=data.get("column_results", []),
            foundation_results=data.get("foundation_results", []),
            stair_results=data.get("stair_results", []),
            aux_results=data.get("aux_results", []),
            neck_column_results=data.get("neck_column_results", []),
            tie_beam_results=data.get("tie_beam_results", []),
            rebar_overrides=data.get("rebar_overrides", {}),
            boq_summary=BOQSummary(**boq_data) if boq_data else BOQSummary(),
        )
