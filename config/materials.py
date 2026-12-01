"""Bảng tra cường độ Bê tông (B15-B35) và Cốt thép (CB240-T đến CB500-V) theo TCVN 5574:2018."""

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class ConcreteGrade:
    name: str          # Cấp độ bền (B15, B20, ...)
    equiv_mac: str     # Mác tương đương tham khảo (M200, M250, ...)
    Rbn: float         # Cường độ chịu nén tiêu chuẩn (MPa)
    Rbtn: float        # Cường độ chịu kéo tiêu chuẩn (MPa)
    Rb: float          # Cường độ chịu nén tính toán (MPa)
    Rbt: float         # Cường độ chịu kéo tính toán (MPa)
    Eb: float          # Mô đun đàn hồi ban đầu (MPa)
    unit_weight: float = 25.0  # Trọng lượng riêng BTCT (kN/m3)


@dataclass(frozen=True)
class RebarGrade:
    name: str          # Nhóm cốt thép (CB240-T, CB300-V, ...)
    surface: str       # "Tròn trơn" hoặc "Thanh vằn"
    Rsn: float         # Cường độ chịu kéo tiêu chuẩn (MPa)
    Rs: float          # Cường độ chịu kéo tính toán (MPa)
    Rsc: float         # Cường độ chịu nén tính toán (MPa)
    Rsw: float         # Cường độ cốt thép ngang (đai) tính toán (MPa)
    Es: float = 200000.0  # Mô đun đàn hồi cốt thép (MPa)


# TCVN 5574:2018 - Bảng 6, Bảng 7, Bảng 9 (Bê tông nặng)
CONCRETE_GRADES: Dict[str, ConcreteGrade] = {
    "B15": ConcreteGrade("B15", "M200", 11.0, 1.10, 8.5, 0.75, 24000.0),
    "B20": ConcreteGrade("B20", "M250", 15.0, 1.35, 11.5, 0.90, 27500.0),
    "B22.5": ConcreteGrade("B22.5", "M300", 16.5, 1.45, 13.0, 1.00, 28750.0),
    "B25": ConcreteGrade("B25", "M350", 18.5, 1.55, 14.5, 1.05, 30000.0),
    "B30": ConcreteGrade("B30", "M400", 22.0, 1.75, 17.0, 1.15, 32500.0),
    "B35": ConcreteGrade("B35", "M450", 25.5, 1.95, 19.5, 1.30, 34500.0),
    "B40": ConcreteGrade("B40", "M500", 29.0, 2.10, 22.0, 1.40, 36000.0),
}

# TCVN 5574:2018 - Bảng 13, Bảng 14 & TCVN 1651:2018
REBAR_GRADES: Dict[str, RebarGrade] = {
    "CB240-T": RebarGrade("CB240-T", "Tròn trơn", 240.0, 210.0, 210.0, 170.0),
    "CB300-T": RebarGrade("CB300-T", "Tròn trơn", 300.0, 260.0, 260.0, 210.0),
    "CB300-V": RebarGrade("CB300-V", "Thanh vằn", 300.0, 260.0, 260.0, 210.0),
    "CB400-V": RebarGrade("CB400-V", "Thanh vằn", 400.0, 350.0, 350.0, 280.0),
    "CB500-V": RebarGrade("CB500-V", "Thanh vằn", 500.0, 435.0, 400.0, 300.0),
}


def get_concrete(grade: str) -> ConcreteGrade:
    if grade not in CONCRETE_GRADES:
        raise ValueError(f"Không tìm thấy cấp độ bền bê tông: {grade}")
    return CONCRETE_GRADES[grade]


def get_rebar(grade: str) -> RebarGrade:
    if grade not in REBAR_GRADES:
        raise ValueError(f"Không tìm thấy nhóm cốt thép: {grade}")
    return REBAR_GRADES[grade]


def calc_xi_R(rebar_grade: str, eps_b2: float = 0.0035) -> float:
    """Tính chiều cao vùng nén giới hạn tương đối xi_R theo TCVN 5574:2018 (Mục 8.1.2.2.3)."""
    rebar = get_rebar(rebar_grade)
    eps_s_el = rebar.Rs / rebar.Es
    return round(0.8 / (1.0 + eps_s_el / eps_b2), 4)


def calc_alpha_R(rebar_grade: str, eps_b2: float = 0.0035) -> float:
    """Tính hệ số mô men giới hạn alpha_R = xi_R * (1 - 0.5 * xi_R)."""
    xi_r = calc_xi_R(rebar_grade, eps_b2)
    return round(xi_r * (1.0 - 0.5 * xi_r), 4)