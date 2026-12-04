"""
core/analysis/ssi_and_short_col.py
Mô-đun cơ học kết cấu chuyên sâu (Đợt 28):
1. Tương tác Đất – Kết cấu SSI: Tính độ cứng gối lò xo đàn hồi 6 DOF (Kx, Ky, Kz, K_rx, K_ry, K_rz)
   từ mô-đun biến dạng đất nền E0 (Móng đơn/băng — TCVN 9362:2012) hoặc nhóm cọc (TCVN 10304:2025).
2. Mô-men lệch tâm giật cấp cột (ΔM = N · Δe): Tự động tính ngẫu lực khi cột biên/góc giảm tiết diện
   lên tầng trên mà ép phẳng mặt ngoài sát biên đất (TCVN 5574:2018 §8.1.2.4).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from config.materials import get_concrete
from core.geometry.layout_resolver import resolve_column_placement
from core.geotech_soil import TCVN9362_SOIL_PRESETS
from models.project_model import ProjectInfo, make_column_axis_id


def compute_foundation_ssi_springs_6dof(info: ProjectInfo) -> Dict[str, Any]:
    """Tính bộ độ cứng lò xo nền đàn hồi 6 DOF (kN/m và kNm/rad) tại chân từng cột hoạt động."""
    from ui.components.foundation_plan_2d import (
        ensure_foundation_layout,
        get_effective_footing_xy_dims,
        get_pile_local_offsets,
    )

    soil = info.soil
    ftype = str(getattr(soil, "foundation_type", "Móng cọc ép") or "Móng cọc ép")
    is_pile = ftype == "Móng cọc ép"
    conc = get_concrete(info.materials.concrete_grade)
    E_conc_kPa = float(conc.Eb) * 1000.0

    if getattr(soil, "soil_input_mode", "quick_tcvn") == "geotech_report" and getattr(soil, "soil_layers", None):
        e0_mpa = float(soil.soil_layers[0].get("E0_MPa", 10.0) or 10.0)
    else:
        pkey = getattr(soil, "soil_preset_key", "ASET_DEO_MEM")
        pr = TCVN9362_SOIL_PRESETS.get(pkey, next(iter(TCVN9362_SOIL_PRESETS.values())))
        e0_mpa = float(pr.get("E0", 10.0) or 10.0)
    E0_kPa = max(3000.0, e0_mpa * 1000.0)
    nu_s = 0.35
    G_s = E0_kPa / (2.0 * (1.0 + nu_s))

    layout = ensure_foundation_layout(info)
    springs_by_axis: Dict[str, Tuple[float, float, float, float, float, float]] = {}
    rows: List[Dict[str, Any]] = []

    if is_pile:
        d_p = max(0.20, float(getattr(soil, "pile_section_mm", 250) or 250) / 1000.0)
        L_p = max(4.0, float(getattr(soil, "pile_length_m", 12.0) or 12.0))
        A_p = d_p * d_p
        I_p = (d_p ** 4) / 12.0
        kz_1 = (E_conc_kPa * A_p) / (0.65 * L_p)
        L_eff_h = max(1.2, min(L_p, 2.2 * ((E_conc_kPa * I_p) / max(E0_kPa, 1000.0)) ** 0.25))
        kh_1 = (12.0 * E_conc_kPa * I_p) / (L_eff_h ** 3)
        sp_m = round(d_p * float(layout.get("pile_spacing_d", 3.0) or 3.0), 3)

        for it in layout.get("items", []):
            ax = str(it.get("axis", "") or "")
            if not ax or not bool(it.get("active", True)):
                continue
            n_p = max(1, int(it.get("n_piles", 2) or 2))
            eta_g = max(0.75, 1.0 - 0.04 * (n_p - 1))
            kz = round(eta_g * n_p * kz_1, 1)
            kx = round(eta_g * n_p * kh_1, 1)
            ky = kx
            offs = get_pile_local_offsets(n_p, str(it.get("orientation", "Phương X")), sp_m)
            sum_x2 = sum(ox * ox for ox, _ in offs)
            sum_y2 = sum(oy * oy for _, oy in offs)
            k_rx = round(max(kz_1 * 0.25, eta_g * kz_1 * sum_y2), 1)
            k_ry = round(max(kz_1 * 0.25, eta_g * kz_1 * sum_x2), 1)
            k_rz = round(max(kh_1 * 0.25, eta_g * kh_1 * (sum_x2 + sum_y2)), 1)
            springs_by_axis[ax] = (kx, ky, kz, k_rx, k_ry, k_rz)
            rows.append({
                "axis_id": ax, "type": f"Đài {n_p} cọc", "Kz_kN_m": kz, "Kx_kN_m": kx,
                "K_rx_kNm_rad": k_rx, "K_ry_kNm_rad": k_ry,
            })
    else:
        for it in layout.get("items", []):
            ax = str(it.get("axis", "") or "")
            if not ax or not bool(it.get("active", True)):
                continue
            bx, by = get_effective_footing_xy_dims(it, is_pile=False)
            eq_r = math.sqrt(max(0.36, bx * by))
            kz = round((2.15 * G_s * eq_r) / (1.0 - nu_s), 1)
            kx = round(0.70 * kz, 1)
            ky = kx
            k_rx = round(kz * (by ** 2) / 10.0, 1)
            k_ry = round(kz * (bx ** 2) / 10.0, 1)
            k_rz = round(kx * ((bx ** 2 + by ** 2) / 10.0), 1)
            springs_by_axis[ax] = (kx, ky, kz, k_rx, k_ry, k_rz)
            rows.append({
                "axis_id": ax, "type": f"{ftype} ({bx:.2f}×{by:.2f}m)", "Kz_kN_m": kz, "Kx_kN_m": kx,
                "K_rx_kNm_rad": k_rx, "K_ry_kNm_rad": k_ry,
            })

    avg_kz = round(sum(r["Kz_kN_m"] for r in rows) / max(len(rows), 1), 1) if rows else 0.0
    avg_kx = round(sum(r["Kx_kN_m"] for r in rows) / max(len(rows), 1), 1) if rows else 0.0
    std_ref = "TCVN 10304:2025 (cọc đàn hồi)" if is_pile else "TCVN 9362:2012 (nền Winkler / Gazetas)"
    memo_md = (
        f"#### 🌍 Thuyết minh Tương tác Đất – Kết cấu SSI ({std_ref})\n\n"
        f"- **Mô hình gối đàn hồi chân cột:** Thay thế gối ngàm cứng tuyệt đối tại {len(rows)} chân cột bằng lò xo 6 bậc tự do "
        f"$(K_x, K_y, K_z, K_{{\\theta x}}, K_{{\\theta y}}, K_{{\\theta z}})$ tính từ $E_0 = {e0_mpa:.1f}\\text{{ MPa}}$ ({ftype}).\n"
        f"- **Độ cứng trung bình:** $K_{{z,\\text{{tb}}}} = {avg_kz:,.0f}\\text{{ kN/m}}$ • $K_{{x,y,\\text{{tb}}}} = {avg_kx:,.0f}\\text{{ kN/m}}$.\n"
        f"- **Ảnh hưởng kết cấu:** Phản ánh chính xác độ lún đàn hồi chênh lệch giữa cột giữa (tải lớn) và cột biên (tải nhỏ), "
        f"tự động phân phối lại mô-men xuống hệ dầm tầng trệt, giằng móng và giảm độ cứng xoay ngàm chân cột so với giả thiết ngàm tuyệt đối."
    )
    return {
        "enabled": True,
        "foundation_type": ftype,
        "E0_MPa": round(e0_mpa, 2),
        "springs_by_axis": springs_by_axis,
        "rows": rows,
        "avg_Kz_kN_m": avg_kz,
        "avg_Kx_kN_m": avg_kx,
        "memo_md": memo_md,
    }


def compute_column_step_eccentricity_moments(
    info: ProjectInfo,
    lt_col_map: Dict[Tuple[int, str], Any],
) -> List[Dict[str, Any]]:
    """
    Tính ngẫu lực mô-men lệch tâm ΔMx = -N · Δey, ΔMy = N · Δex phát sinh khi cột biên/góc
    giảm tiết diện từ tầng dưới lên tầng trên mà vẫn ép phẳng mặt ngoài sát biên đất (TCVN 5574:2018 §8.1.2.4).
    """
    if len(info.stories) < 2:
        return []
    out: List[Dict[str, Any]] = []
    for s_idx in range(len(info.stories) - 1):
        st_lo = info.stories[s_idx]
        st_hi = info.stories[s_idx + 1]
        for xl in info.grid.x_labels:
            for yl in info.grid.y_labels:
                ax = make_column_axis_id(xl, yl)
                if hasattr(info, "is_column_active") and not (info.is_column_active(ax, story_index=s_idx) and info.is_column_active(ax, story_index=s_idx + 1)):
                    continue
                cb_lo, ch_lo = info.get_column_section_mm(st_lo, ax)
                cb_hi, ch_hi = info.get_column_section_mm(st_hi, ax)
                pl_lo = resolve_column_placement(info, ax, cb_lo, ch_lo, use_eccentric=True, story_index=s_idx)
                pl_hi = resolve_column_placement(info, ax, cb_hi, ch_hi, use_eccentric=True, story_index=s_idx + 1)
                dex = round(float(pl_hi["x_center_m"]) - float(pl_lo["x_center_m"]), 4)
                dey = round(float(pl_hi["y_center_m"]) - float(pl_lo["y_center_m"]), 4)
                if abs(dex) <= 1e-4 and abs(dey) <= 1e-4:
                    continue
                c_hi = lt_col_map.get((s_idx + 1, ax))
                n_des = float(getattr(c_hi, "cum_des_kN", 0.0) or 0.0)
                if n_des <= 1e-3:
                    continue
                out.append({
                    "level_idx": s_idx + 1,
                    "axis_id": ax,
                    "story_below": st_lo.name,
                    "story_above": st_hi.name,
                    "N_above_des_kN": round(n_des, 1),
                    "dex_mm": round(dex * 1000.0, 1),
                    "dey_mm": round(dey * 1000.0, 1),
                    "dMy_kNm": round(n_des * dex, 2),
                    "dMx_kNm": round(-n_des * dey, 2),
                })
    return out
