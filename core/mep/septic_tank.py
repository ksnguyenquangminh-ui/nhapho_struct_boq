"""Tính toán Bể tự hoại 3 ngăn (50% chứa - 25% lắng - 25% lọc) & kiểm tra va chạm móng/lưới trục."""

from __future__ import annotations

import math

from core.mep.mep_models import MEPProjectInput
from core.mep.mep_plumbing_models import SepticTankResult


def design_septic_tank(
    mep_input: MEPProjectInput,
    retention_days: float = 2.0,
    sludge_years: float = 3.0,
) -> SepticTankResult:
    """Thiết kế bể tự hoại 3 ngăn chuẩn TCVN 4474:1987 / TCXDVN 51:2008 và kiểm tra xung đột móng."""
    occ = max(2, int(mep_input.occupants))
    # Thể tích hữu ích V_u = V_nước (lưu 2 ngày, 160 L/người·ngày) + V_cặn (45 L/người·năm × 3 năm)
    v_water = occ * 0.16 * float(retention_days)
    v_sludge = occ * 0.045 * float(sludge_years)
    v_useful = round(max(3.0, math.ceil((v_water + v_sludge) * 4.0) / 4.0), 2)

    water_depth_m = 1.40  # TCVN 4474: chiều sâu nước tối thiểu >= 1.2m
    freeboard_m = 0.35
    total_depth_m = round(water_depth_m + freeboard_m, 2)

    # Định hình kích thước mặt bằng đảm bảo tỉ lệ L/W >= 1.5 và gọn trong bước lưới nhà phố
    width_m = round(min(1.60, max(1.10, mep_input.width_m * 0.28)), 2)
    length_m = round(max(2.20, v_useful / (width_m * water_depth_m)), 2)
    if length_m < 1.5 * width_m:
        length_m = round(1.5 * width_m, 2)
    v_actual = round(length_m * width_m * water_depth_m, 2)

    # Phân 3 ngăn theo tỉ lệ chuẩn 50% (Chứa) - 25% (Lắng) - 25% (Lọc)
    l1 = round(length_m * 0.50, 2)
    l2 = round(length_m * 0.25, 2)
    l3 = round(length_m - l1 - l2, 2)

    # Kiểm tra va chạm với bước lưới cột & chiều sâu đặt móng Kết cấu
    xs = list(mep_input.grid_x_m or [0.0, mep_input.width_m])
    ys = list(mep_input.grid_y_m or [0.0, mep_input.length_m])
    bay_x_max = max((xs[i + 1] - xs[i] for i in range(len(xs) - 1)), default=mep_input.width_m)
    bay_y_max = max((ys[i + 1] - ys[i] for i in range(len(ys) - 1)), default=mep_input.length_m)

    # Dự phòng vùng đài móng/cổ cột mỗi phía tối thiểu 0.65m
    clear_x = bay_x_max - 1.30
    clear_y = bay_y_max - 1.30
    fits_in_bay = (width_m <= clear_x and length_m <= clear_y) or (length_m <= clear_x and width_m <= clear_y)

    warnings: list[str] = []
    clash = False
    if not fits_in_bay:
        clash = True
        warnings.append(
            f"Kích thước bể ({length_m:.2f}×{width_m:.2f}m) sát vùng đài móng/đà kiềng trong ô lưới lớn nhất ({bay_x_max:.2f}×{bay_y_max:.2f}m) — cần bố trí thành bể tránh đài móng hoặc đổi sang bồn tự hoại Composite đúc sẵn."
        )
    if (total_depth_m + 0.25) > float(mep_input.foundation_depth_m) + 0.40 and not mep_input.has_basement:
        warnings.append(
            f"Đáy bể sâu ~{total_depth_m + 0.25:.2f}m sâu hơn cốt đáy móng ({mep_input.foundation_depth_m:.2f}m): khi đào hố bể cần giật cấp cách mép móng ≥ 1.0m tránh sụt trượt đất dưới đế móng."
        )

    warn_txt = " ".join(warnings) if warnings else "Vị trí bể nằm gọn trong khoảng trống giữa các trục móng, không xung đột đài móng."

    return SepticTankResult(
        occupants=occ,
        retention_days=round(retention_days, 1),
        sludge_years=round(sludge_years, 1),
        volume_useful_m3=v_actual,
        length_m=length_m,
        width_m=width_m,
        water_depth_m=water_depth_m,
        freeboard_m=freeboard_m,
        total_depth_m=total_depth_m,
        chamber_lengths_m=[l1, l2, l3],
        inlet_dn_mm=114,
        outlet_dn_mm=114,
        vent_dn_mm=60,
        wall_thickness_mm=200,
        clash_detected=clash,
        foundation_clash_warning=warn_txt,
        overall_ok=bool(v_actual >= 3.0 and water_depth_m >= 1.2),
    )
