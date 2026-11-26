"""Danh mục đường kính cốt thép (D6-D25), diện tích mặt cắt (mm2) và trọng lượng riêng (kg/m)."""

from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class RebarSize:
    diameter_mm: int
    area_mm2: float
    weight_kg_per_m: float


# Theo TCVN 1651-1:2018 & TCVN 1651-2:2018 (tỷ trọng thép 7850 kg/m3)
REBAR_CATALOG: Dict[int, RebarSize] = {
    6: RebarSize(6, 28.3, 0.222),
    8: RebarSize(8, 50.3, 0.395),
    10: RebarSize(10, 78.5, 0.617),
    12: RebarSize(12, 113.1, 0.888),
    14: RebarSize(14, 153.9, 1.208),
    16: RebarSize(16, 201.1, 1.578),
    18: RebarSize(18, 254.5, 1.998),
    20: RebarSize(20, 314.2, 2.466),
    22: RebarSize(22, 380.1, 2.984),
    25: RebarSize(25, 490.9, 3.853),
}

STANDARD_DIAMETERS: List[int] = list(REBAR_CATALOG.keys())
SLAB_DIAMETERS: List[int] = [8, 10, 12]
STIRRUP_DIAMETERS: List[int] = [6, 8, 10]
BEAM_COL_DIAMETERS: List[int] = [14, 16, 18, 20, 22, 25]


def get_rebar_area_mm2(diameter_mm: int, count: int = 1) -> float:
    """Tổng diện tích cốt thép (mm2) cho n thanh đường kính d."""
    return round(REBAR_CATALOG[diameter_mm].area_mm2 * count, 2)


def get_slab_rebar_area_mm2_per_m(diameter_mm: int, spacing_mm: int) -> float:
    """Diện tích cốt thép trên 1m bề rộng bản sàn (mm2/m) với khoảng cách a (mm)."""
    if spacing_mm <= 0:
        raise ValueError("Khoảng cách rải thép phải lớn hơn 0.")
    return round(REBAR_CATALOG[diameter_mm].area_mm2 * (1000.0 / spacing_mm), 2)


def get_rebar_weight_kg(diameter_mm: int, length_m: float) -> float:
    """Khối lượng thép (kg) cho chiều dài cho trước (m)."""
    return round(REBAR_CATALOG[diameter_mm].weight_kg_per_m * length_m, 3)