"""Bóc tách khối lượng đào đất hố móng, đắp đất, vận chuyển, bê tông lót và mét dài cọc ép."""

from typing import Dict, List, Tuple

from core.boq import (
    BOQLineItem,
    BOQSettings,
    apply_waste,
    get_effective_foundations,
    get_grid_counts_and_lengths,
    get_story_columns_detailed,
    get_tie_beam_lengths,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


def _frustum_excavation_m3(L_m: float, B_m: float, H_m: float, margin_m: float, slope_k: float) -> float:
    """Thể tích đào hố móng hình chóp cụt mở rộng đáy mỗi bên `margin_m` và mái dốc `slope_k`."""
    a_bot = L_m + 2.0 * margin_m
    b_bot = B_m + 2.0 * margin_m
    a_top = a_bot + 2.0 * slope_k * H_m
    b_top = b_bot + 2.0 * slope_k * H_m
    area_bot = a_bot * b_bot
    area_top = a_top * b_top
    area_mid = ((a_bot + a_top) / 2.0) * ((b_bot + b_top) / 2.0)
    return (H_m / 6.0) * (area_bot + area_top + 4.0 * area_mid)


def calc_earthwork_boq(
    info: ProjectInfo,
    results: ProjectResults,
    settings: BOQSettings,
    submerged_concrete_m3: float = 0.0,
) -> Tuple[List[BOQLineItem], Dict[str, float]]:
    """
    Tính toàn bộ khối lượng công tác đất & bê tông lót phần ngầm (không đào/đổ lót trùng Móng băng).
    Trả về: (danh sách dòng BOQLineItem, từ điển tổng hợp chỉ số đất & BT lót & cọc).
    """
    items: List[BOQLineItem] = []
    founds = get_effective_foundations(info, results)
    grid = get_grid_counts_and_lengths(info)
    t1_cols = (
        get_story_columns_detailed(info, info.stories[0], 0, results, settings)
        if info.stories
        else []
    )
    tie_info = get_tie_beam_lengths(info, t1_cols)

    # 1. Đào đất hố móng & Bê tông lót móng
    v_exc_found = 0.0
    v_lean_found = 0.0
    total_pile_m = 0.0
    total_pile_count = 0

    for f in founds:
        L_m = float(f["L_m"])
        B_m = float(f["B_m"])
        Df_m = float(f.get("Df_m", info.soil.foundation_depth_m))
        h_exc = Df_m + settings.lean_concrete_thick_m

        v_exc_found += _frustum_excavation_m3(
            L_m, B_m, h_exc, settings.excavation_margin_m, settings.excavation_slope_k
        )
        ext = settings.lean_concrete_extend_m
        v_lean_found += (L_m + 2.0 * ext) * (B_m + 2.0 * ext) * settings.lean_concrete_thick_m

        if f.get("foundation_type") == "Móng cọc ép":
            p_cnt = int(f.get("pile_count", 0))
            p_len = float(f.get("pile_length_m", getattr(info.soil, "pile_length_m", 12.0)) or 12.0)
            total_pile_count += p_cnt
            total_pile_m += p_cnt * p_len

    # Chống tính chồng lấn hố đào quá diện tích khu đất (hệ số trần = diện tích nhà * chiều sâu * 1.15)
    max_site_exc = info.grid.footprint_area_m2 * (info.soil.foundation_depth_m + 0.1) * 1.15
    v_exc_found_capped = min(v_exc_found, max_site_exc)

    n_f, g_f = apply_waste(v_exc_found_capped, 0.0)
    items.append(
        BOQLineItem(
            category="Đào đắp & BT lót",
            story_name="Phần Móng",
            element_name=f"Đào đất hố móng ({len(founds)} cấu kiện {info.soil.foundation_type})",
            unit="m³",
            net_qty=n_f,
            waste_pct=0.0,
            gross_qty=g_f,
            formula_note=f"Mở rộng mép {settings.excavation_margin_m}m, ta-luy k={settings.excavation_slope_k}, trần diện tích đất",
        )
    )

    # 2. Đào rãnh đà kiềng & BT lót đà kiềng (chỉ tính phần nằm giữa các hố móng, không trùng Móng băng)
    dk_b_m = settings.tie_beam_b_mm / 1000.0
    dk_h_m = settings.tie_beam_h_mm / 1000.0
    if info.soil.foundation_type == "Móng băng":
        avg_b_strip = (sum(float(f["B_m"]) for f in founds) / len(founds)) if founds else 1.2
        net_dk_len = max(0.0, tie_info["center_len_m"] - grid["n_x_beams"] * avg_b_strip)
    else:
        net_dk_len = max(0.0, min(tie_info["net_len_m"], tie_info["center_len_m"] - len(founds) * 0.8))

    v_exc_dk = net_dk_len * (dk_b_m + 0.30) * (dk_h_m + settings.lean_concrete_thick_m)
    v_lean_dk = net_dk_len * (dk_b_m + 2.0 * settings.lean_concrete_extend_m) * settings.lean_concrete_thick_m

    n_dk, g_dk = apply_waste(v_exc_dk, 0.0)
    items.append(
        BOQLineItem(
            category="Đào đắp & BT lót",
            story_name="Phần Móng",
            element_name="Đào rãnh đà kiềng",
            unit="m³",
            net_qty=n_dk,
            waste_pct=0.0,
            gross_qty=g_dk,
            formula_note=f"L_net≈{net_dk_len:.1f}m × rộng {(dk_b_m + 0.30):.2f}m × sâu {(dk_h_m + 0.1):.2f}m ({tie_info['mode_note']})",
        )
    )

    # 3. Đào đất & BT lót Bể ngầm / Bể tự hoại (nếu có trong aux_results)
    v_exc_tank = 0.0
    v_lean_tank = 0.0
    v_tank_outer = 0.0
    for aux in results.aux_results:
        if aux.get("kind") == "tank":
            tw = aux["wall_thick_mm"] / 1000.0
            tb = aux["bottom_thick_mm"] / 1000.0
            tt = aux["top_thick_mm"] / 1000.0
            L_o = aux["inner_L_m"] + 2.0 * tw
            B_o = aux["inner_B_m"] + 2.0 * tw
            H_o = aux["inner_H_m"] + tb + tt
            v_tank_outer += L_o * B_o * H_o
            v_exc_tank += _frustum_excavation_m3(
                L_o, B_o, H_o + settings.lean_concrete_thick_m, 0.3, 0.2
            )
            ext = settings.lean_concrete_extend_m
            v_lean_tank += (L_o + 2.0 * ext) * (B_o + 2.0 * ext) * settings.lean_concrete_thick_m

    if v_exc_tank > 0:
        nt, gt = apply_waste(v_exc_tank, 0.0)
        items.append(
            BOQLineItem(
                category="Đào đắp & BT lót",
                story_name="Phần Móng",
                element_name="Đào đất hố bể nước ngầm / bể tự hoại",
                unit="m³",
                net_qty=nt,
                waste_pct=0.0,
                gross_qty=gt,
                formula_note="Tính theo kích thước phủ bì bể + mở rộng thi công 0.3m",
            )
        )

    # 4. Tổng hợp Bê tông lót B7.5 (M100)
    total_lean_net = v_lean_found + v_lean_dk + v_lean_tank
    n_lean, g_lean = apply_waste(total_lean_net, settings.waste_concrete_pct)
    items.append(
        BOQLineItem(
            category="Đào đắp & BT lót",
            story_name="Phần Móng",
            element_name=f"Bê tông lót {info.materials.lean_concrete_grade} dày {int(settings.lean_concrete_thick_m * 1000)}mm (móng + đà kiềng + bể)",
            unit="m³",
            net_qty=n_lean,
            waste_pct=settings.waste_concrete_pct,
            gross_qty=g_lean,
            formula_note=f"Móng {v_lean_found:.2f} + Đà kiềng {v_lean_dk:.2f} + Bể {v_lean_tank:.2f} m³",
        )
    )

    # 5. Đắp đất hố móng hoàn trả & Vận chuyển đất thừa đổ bãi
    total_exc_m3 = round(v_exc_found_capped + v_exc_dk + v_exc_tank, 2)
    occupied_underground = submerged_concrete_m3 + total_lean_net + v_tank_outer
    backfill_m3 = round(max(0.0, total_exc_m3 - occupied_underground), 2)
    disposal_m3 = round(max(0.0, total_exc_m3 - backfill_m3), 2)

    items.append(
        BOQLineItem(
            category="Đào đắp & BT lót",
            story_name="Phần Móng",
            element_name="Đắp đất hoàn trả hố móng (đầm chặt)",
            unit="m³",
            net_qty=backfill_m3,
            waste_pct=0.0,
            gross_qty=backfill_m3,
            formula_note=f"Tổng đào ({total_exc_m3:.2f}) - Khối tích kết cấu chiếm chỗ ({occupied_underground:.2f})",
        )
    )
    items.append(
        BOQLineItem(
            category="Đào đắp & BT lót",
            story_name="Phần Móng",
            element_name="Vận chuyển đất thừa đổ bãi (đất nguyên thổ)",
            unit="m³",
            net_qty=disposal_m3,
            waste_pct=0.0,
            gross_qty=disposal_m3,
            formula_note="Bằng phần khối tích móng, đà kiềng, BT lót và bể ngầm chiếm chỗ",
        )
    )

    # 6. Ép cọc BTCT (nếu chọn giải pháp Móng cọc ép)
    if total_pile_m > 0:
        items.append(
            BOQLineItem(
                category="Đào đắp & BT lót",
                story_name="Phần Móng",
                element_name=f"Cọc ép BTCT {info.soil.pile_section_mm}×{info.soil.pile_section_mm} ({total_pile_count} tim cọc)",
                unit="md",
                net_qty=round(total_pile_m, 1),
                waste_pct=0.0,
                gross_qty=round(total_pile_m, 1),
                formula_note=f"{total_pile_count} cọc × chiều dài thiết kế (tính theo mét dài cọc ép)",
            )
        )

    summary = {
        "total_excavation_m3": total_exc_m3,
        "total_backfill_m3": backfill_m3,
        "total_disposal_m3": disposal_m3,
        "total_lean_concrete_net_m3": n_lean,
        "total_lean_concrete_gross_m3": g_lean,
        "total_pile_count": total_pile_count,
        "total_pile_length_m": round(total_pile_m, 1),
    }
    return items, summary