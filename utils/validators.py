"""Kiểm tra cấu tạo kết cấu và tính chiều dài neo, nối chồng theo TCVN 5574:2018."""

from dataclasses import dataclass
from typing import Any, Dict, List

from config.materials import get_concrete, get_rebar


@dataclass(frozen=True)
class AnchorageLapSpec:
    diameter_mm: int
    R_bond_MPa: float
    l0_an_mm: int            # Chiều dài neo cơ sở l_0,an
    l_an_tension_mm: int     # Chiều dài neo vùng kéo (làm tròn bội 10mm)
    l_an_comp_mm: int        # Chiều dài neo vùng nén
    l_lap_tension_mm: int    # Chiều dài nối chồng vùng kéo (50% tại 1 mặt cắt)
    l_lap_comp_mm: int       # Chiều dài nối chồng vùng nén
    ratio_lan_d: float       # Hệ số l_an_kéo / d
    ratio_lap_d: float       # Hệ số l_lap_kéo / d


def _round_up_10(val_mm: float) -> int:
    return int(((val_mm + 9.999) // 10) * 10)


def calc_anchorage_and_lap(
    diameter_mm: int,
    concrete_grade: str,
    rebar_grade: str,
) -> AnchorageLapSpec:
    """
    Tính chiều dài neo & nối chồng theo Mục 10.3.22 - 10.3.28 (TCVN 5574:2018).
    - R_bond = eta1 * eta2 * Rbt
      + eta1 = 2.5 cho thép thanh vằn, 1.5 cho thép tròn trơn
      + eta2 = 1.0 cho d <= 32mm
    - l_0,an = (Rs * d) / (4 * R_bond)
    """
    conc = get_concrete(concrete_grade)
    rebar = get_rebar(rebar_grade)

    eta1 = 2.5 if rebar.surface == "Thanh vằn" else 1.5
    eta2 = 1.0 if diameter_mm <= 32 else 0.9
    r_bond = round(eta1 * eta2 * conc.Rbt, 3)

    l0_an = (rebar.Rs * diameter_mm) / (4.0 * r_bond)

    # Chiều dài neo yêu cầu (alpha = 1.0 kéo, 0.75 nén)
    l_an_t = max(1.0 * l0_an, 0.3 * l0_an, 10.0 * diameter_mm, 200.0)
    l_an_c = max(0.75 * l0_an, 0.2 * l0_an, 10.0 * diameter_mm, 200.0)

    # Chiều dài nối chồng không hàn (alpha = 1.2 kéo, 0.9 nén - tỷ lệ nối <= 50%)
    l_lap_t = max(1.2 * l0_an, 0.4 * 1.2 * l0_an, 20.0 * diameter_mm, 250.0)
    l_lap_c = max(0.9 * l0_an, 0.4 * 0.9 * l0_an, 20.0 * diameter_mm, 250.0)

    l0_r = _round_up_10(l0_an)
    lan_t_r = _round_up_10(l_an_t)
    lan_c_r = _round_up_10(l_an_c)
    lap_t_r = _round_up_10(l_lap_t)
    lap_c_r = _round_up_10(l_lap_c)

    return AnchorageLapSpec(
        diameter_mm=diameter_mm,
        R_bond_MPa=r_bond,
        l0_an_mm=l0_r,
        l_an_tension_mm=lan_t_r,
        l_an_comp_mm=lan_c_r,
        l_lap_tension_mm=lap_t_r,
        l_lap_comp_mm=lap_c_r,
        ratio_lan_d=round(lan_t_r / diameter_mm, 1),
        ratio_lap_d=round(lap_t_r / diameter_mm, 1),
    )


def validate_beam_detailing(beam_res: Dict[str, Any]) -> List[str]:
    """Kiểm tra nhanh các quy chuẩn cấu tạo dầm nhà phố (L/h, hàm lượng, cắt thép)."""
    warnings: List[str] = []
    span_mm = beam_res["span_m"] * 1000.0
    h_mm = beam_res["h_mm"]
    b_mm = beam_res["b_mm"]
    bid = beam_res["beam_id"]

    # 1. Tỷ số độ mảnh chiều cao dầm L/h (khuyến nghị 8 <= L/h <= 16)
    lh_ratio = span_mm / h_mm
    if lh_ratio > 16.0:
        warnings.append(
            f"[{bid}] Tỷ số L/h = {lh_ratio:.1f} > 16: dầm mảnh, dễ võng — nên tăng chiều cao h."
        )
    if b_mm < 150:
        warnings.append(f"[{bid}] Bề rộng dầm b = {b_mm}mm < 150mm: khó thi công đầm bê tông.")

    # 2. Kiểm tra vùng gối/nhịp không đạt hoặc hàm lượng quá cao
    for sec_key, sec_name in [
        ("top_left", "Gối trái"),
        ("bot_mid", "Nhịp"),
        ("top_right", "Gối phải"),
    ]:
        sec = beam_res[sec_key]
        if not sec["ok"]:
            warnings.append(f"[{bid} - {sec_name}] {sec['note'] or 'Không đạt chịu uốn.'}")
        elif sec["mu_pct"] > 2.0:
            warnings.append(
                f"[{bid} - {sec_name}] Hàm lượng thép μ = {sec['mu_pct']}% > 2.0%: nên tăng chiều cao dầm để tiết kiệm thép."
            )

    if not beam_res["shear"]["ok"]:
        warnings.append(f"[{bid} - Cắt] {beam_res['shear']['note']}")

    return warnings


def validate_column_detailing(col_res: Dict[str, Any], concrete_grade: str) -> List[str]:
    """Kiểm tra cấu tạo cột: hệ số nén dọc v = N/(Rb*b*h), độ mảnh và hàm lượng cốt thép."""
    warnings: List[str] = []
    conc = get_concrete(concrete_grade)
    cid = col_res["col_id"]
    b_mm = col_res["b_mm"]
    h_mm = col_res["h_mm"]

    # Hệ số nén dọc (nên <= 0.65 với nhà phố thông thường để đảm bảo dẻo)
    axial_ratio = (col_res["N_design_kN"] * 1000.0) / (conc.Rb * b_mm * h_mm)
    if axial_ratio > 0.75:
        warnings.append(
            f"[{cid}] Hệ số nén dọc N/(Rb·b·h) = {axial_ratio:.2f} > 0.75: cột chịu nén quá căng, cần tăng tiết diện."
        )
    elif axial_ratio > 0.65:
        warnings.append(
            f"[{cid}] Hệ số nén dọc = {axial_ratio:.2f} (khá cao, khuyến nghị <= 0.65)."
        )

    if col_res["slenderness_lambda"] > 60:
        warnings.append(f"[{cid}] Độ mảnh λ = {col_res['slenderness_lambda']} > 60: cột quá mảnh.")

    if col_res["overall_status"] != "ĐẠT":
        warnings.append(f"[{cid}] {col_res['overall_status']}: {col_res.get('note', '')}")

    return warnings