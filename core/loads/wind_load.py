"""Tính tải trọng gió tác dụng lên công trình nhà phố dưới 7 tầng theo TCVN 2737:2023."""

from dataclasses import dataclass
from typing import Dict, List, Tuple

from config.load_standards import (
    IMPORTANCE_FACTORS,
    WIND_CONVERSION_20Y_TO_10Y,
    WIND_GAMMA_F,
    WIND_ZONES_W0_DAN_M2,
)
from models.project_model import ProjectInfo

# TCVN 2737:2023 - Bảng 8: Thông số dạng địa hình (zg, zmin, alpha, k_max)
TERRAIN_PARAMS: Dict[str, Dict[str, float]] = {
    "A": {"zg": 213.36, "zmin": 2.13, "alpha": 11.5, "k_max": 1.99},
    "B": {"zg": 274.32, "zmin": 4.57, "alpha": 9.5, "k_max": 1.97},
    "C": {"zg": 365.76, "zmin": 9.14, "alpha": 7.0, "k_max": 1.98},
}


@dataclass
class StoryWindLoad:
    story_name: str
    elevation_m: float
    ze_m: float
    k_ze: float
    c_windward: float
    c_leeward: float
    wk_windward_kN_m2: float
    wk_leeward_kN_m2: float
    wd_total_kN_m2: float
    tributary_height_m: float
    force_k_kN: float
    force_d_kN: float
    k_h: float = 0.0
    shielded_ratio: float = 0.0
    shielded_note: str = ""
    effective_width_b_m: float = 0.0


def calc_equivalent_height_ze(z_m: float, total_h_m: float, width_b_m: float) -> float:
    """Xác định độ cao tương đương ze theo Mục 10.2.4 - TCVN 2737:2023."""
    if total_h_m <= width_b_m:
        return total_h_m
    if total_h_m <= 2.0 * width_b_m:
        return width_b_m if z_m <= width_b_m else total_h_m
    # Trường hợp h > 2b
    if z_m <= width_b_m:
        return width_b_m
    if z_m >= total_h_m - width_b_m:
        return total_h_m
    return z_m


def calc_k_ze(ze_m: float, terrain_category: str) -> float:
    """Tính hệ số thay đổi áp lực gió theo độ cao và địa hình k(ze) - Bảng 8 & Công thức (4)."""
    params = TERRAIN_PARAMS.get(terrain_category, TERRAIN_PARAMS["C"])
    z_eff = max(ze_m, params["zmin"])
    k_val = 2.01 * ((z_eff / params["zg"]) ** (2.0 / params["alpha"]))
    return round(min(k_val, params["k_max"]), 4)


def calc_aerodynamic_coeffs(h_m: float, d_m: float) -> Tuple[float, float]:
    """
    Nội suy hệ số khí động tường đón gió (c_D > 0) và tường hút gió (c_E < 0)
    theo tỷ lệ h/d (Phụ lục F.4, Bảng F.4 - TCVN 2737:2023).
    """
    ratio = h_m / max(d_m, 0.1)
    if ratio <= 0.25:
        return 0.7, -0.3
    if ratio <= 1.0:
        t = (ratio - 0.25) / (1.0 - 0.25)
        c_d = 0.7 + t * (0.8 - 0.7)
        c_e = -0.3 + t * (-0.5 - (-0.3))
        return round(c_d, 3), round(c_e, 3)
    if ratio <= 5.0:
        t = (ratio - 1.0) / (5.0 - 1.0)
        c_d = 0.8
        c_e = -0.5 + t * (-0.7 - (-0.5))
        return round(c_d, 3), round(c_e, 3)
    return 0.8, -0.7


def calc_story_effective_wind_width_m(project_info: ProjectInfo, story_index: int, direction: str = "Y") -> float:
    """
    Tính bề rộng đón gió thực tế (m) của tầng `story_index` có xét trường hợp Tầng Tum / giật cấp thu hẹp:
    - Phương Y (gió thổi mặt tiền/hậu): quét các dải nhịp theo phương X.
    - Phương X (gió thổi mặt hông): quét các dải nhịp theo phương Y.
    Một dải nhịp được coi là có mặt đón gió nếu có ít nhất 1 ô sàn không 'Trống' trong dải đó
    HOẶC có cột hoạt động trên trục tương ứng. Với tầng đủ kết cấu trả về đúng tổng bề rộng lưới.
    """
    grid = project_info.grid
    dir_u = direction.upper()
    full_b = float(grid.total_width_m if dir_u == "Y" else grid.total_length_m)
    if not (0 <= int(story_index) < len(project_info.stories)):
        return round(full_b, 3)

    story = project_info.stories[int(story_index)]
    x_spans = list(grid.x_spans_m)
    y_spans = list(grid.y_spans_m)
    x_labels = list(grid.x_labels)
    y_labels = list(grid.y_labels)
    nx_b, ny_b = len(x_spans), len(y_spans)
    if nx_b <= 0 or ny_b <= 0:
        return round(full_b, 3)

    from models.project_model import make_column_axis_id

    def _col_act(ix_c: int, iy_c: int) -> bool:
        if not hasattr(project_info, "is_column_active"):
            return True
        return bool(project_info.is_column_active(make_column_axis_id(x_labels[ix_c], y_labels[iy_c]), story_index=int(story_index)))

    if dir_u == "Y":
        eff = 0.0
        for ix in range(nx_b):
            has_slab = any(project_info.get_bay_mode(story, ix, iy) != "Trống" for iy in range(ny_b))
            has_col_pair = any(_col_act(ix, iy) and _col_act(ix + 1, iy) for iy in range(len(y_labels)))
            if has_slab or has_col_pair:
                eff += float(x_spans[ix])
        return round(eff if eff > 0.2 else full_b, 3)

    eff = 0.0
    for iy in range(ny_b):
        has_slab = any(project_info.get_bay_mode(story, ix, iy) != "Trống" for ix in range(nx_b))
        has_col_pair = any(_col_act(ix, iy) and _col_act(ix, iy + 1) for ix in range(len(x_labels)))
        if has_slab or has_col_pair:
            eff += float(y_spans[iy])
    return round(eff if eff > 0.2 else full_b, 3)


def calc_wind_loads_by_story(
    project_info: ProjectInfo,
    direction: str = "Y",
    gust_factor_Gf: float = 0.85,
    parapet_height_m: float = 1.0,
) -> List[StoryWindLoad]:
    """
    Tính lực gió phân bố và lực gió tập trung tại cao trình sàn từng tầng.
    - direction = "Y": Gió thổi vào mặt tiền/mặt hậu (bề rộng đón gió B = tổng nhịp X, chiều sâu D = tổng nhịp Y).
    - direction = "X": Gió thổi vào mặt hông nhà (bề rộng đón gió B = tổng nhịp Y, chiều sâu D = tổng nhịp X).
    """
    stories = project_info.stories
    if not stories:
        return []

    w0_kN_m2 = WIND_ZONES_W0_DAN_M2[project_info.wind_zone] / 100.0
    w3s_10 = w0_kN_m2 * WIND_CONVERSION_20Y_TO_10Y
    gamma_n = IMPORTANCE_FACTORS.get(project_info.importance_class, 1.0)

    above_g = (
        float(project_info.get_basement_above_ground_m())
        if hasattr(project_info, "get_basement_above_ground_m")
        else 0.0
    )
    total_h = round(above_g + project_info.total_height_m + max(0.0, float(parapet_height_m)), 2)
    if direction.upper() == "Y":
        width_b = project_info.grid.total_width_m
        depth_d = project_info.grid.total_length_m
    else:
        width_b = project_info.grid.total_length_m
        depth_d = project_info.grid.total_width_m

    c_d, c_e = calc_aerodynamic_coeffs(total_h, depth_d)
    k_h = calc_k_ze(total_h, project_info.terrain_category)

    results: List[StoryWindLoad] = []
    current_elev = round(above_g, 2)

    side_exp = str(getattr(project_info, "wind_side_exposure", "Độc lập (không che chắn)") or "Độc lập (không che chắn)")
    nb_h = max(0.0, float(getattr(project_info, "wind_neighbor_height_m", 0.0) or 0.0))
    apply_side_shield = (
        direction.upper() == "X"
        and nb_h > 1e-4
        and side_exp in ("Liền kề 1 bên", "Liền kề 2 bên")
    )

    for idx, story in enumerate(stories):
        current_elev = round(current_elev + story.height_m, 2)
        ze = calc_equivalent_height_ze(current_elev, total_h, width_b)
        k_ze = calc_k_ze(ze, project_info.terrain_category)

        # Chiều cao truyền tải gió về cao trình sàn tầng hiện tại
        h_below = story.height_m / 2.0
        if idx < len(stories) - 1:
            h_above = stories[idx + 1].height_m / 2.0
        else:
            h_above = parapet_height_m  # Tường lan can sân thượng / sê nô mái
        h_trib = round(h_below + h_above, 3)

        # Áp lực gió tiêu chuẩn mặt đón D dùng k(ze), mặt hút E dùng k(h) (Mục 10.2.4 & Phụ lục F.4 TCVN 2737:2023)
        wk_windward = round(w3s_10 * k_ze * c_d * gust_factor_Gf, 4)
        wk_leeward = round(w3s_10 * k_h * abs(c_e) * gust_factor_Gf, 4)

        r_cov = 0.0
        s_note = ""
        if apply_side_shield and h_trib > 1e-6:
            z_bot = current_elev - h_below
            z_top = current_elev + h_above
            h_cov = max(0.0, min(z_top, nb_h) - z_bot)
            r_cov = round(min(1.0, h_cov / h_trib), 3)
            if side_exp == "Liền kề 2 bên":
                wk_windward = round(wk_windward * (1.0 - r_cov), 4)
                wk_leeward = round(wk_leeward * (1.0 - r_cov), 4)
                s_note = (
                    f"Che 2 bên {int(round(r_cov * 100))}% (nhà bên {nb_h:.1f}m)"
                    if r_cov > 1e-3
                    else "Vượt trên nhà bên (100%)"
                )
            else:
                # Liền kề 1 bên: trường hợp bất lợi gió thổi vào hông hở (đẩy 100%, chỉ giảm hút mặt bị che)
                wk_leeward = round(wk_leeward * (1.0 - r_cov), 4)
                s_note = (
                    f"Che hút 1 bên {int(round(r_cov * 100))}% (đẩy 100%)"
                    if r_cov > 1e-3
                    else "Vượt trên nhà bên (100%)"
                )

        story_b_eff = calc_story_effective_wind_width_m(project_info, idx, direction=direction)
        wk_total = wk_windward + wk_leeward
        wd_total = round(wk_total * WIND_GAMMA_F * gamma_n, 4)
        force_k = round(wk_total * story_b_eff * h_trib, 2)
        force_d = round(wd_total * story_b_eff * h_trib, 2)

        results.append(
            StoryWindLoad(
                story_name=story.name,
                elevation_m=current_elev,
                ze_m=round(ze, 2),
                k_ze=k_ze,
                c_windward=c_d,
                c_leeward=c_e,
                wk_windward_kN_m2=wk_windward,
                wk_leeward_kN_m2=wk_leeward,
                wd_total_kN_m2=wd_total,
                tributary_height_m=h_trib,
                force_k_kN=force_k,
                force_d_kN=force_d,
                k_h=k_h,
                shielded_ratio=r_cov,
                shielded_note=s_note,
                effective_width_b_m=story_b_eff,
            )
        )

    return results


def calc_semi_basement_wind_load(
    project_info: ProjectInfo,
    direction: str = "Y",
    gust_factor_Gf: float = 0.85,
    parapet_height_m: float = 1.0,
) -> StoryWindLoad | None:
    """
    Tính lực gió tác dụng tại cốt nắp Bán hầm (±0.00, cao `above_g` so với mặt đất tự nhiên)
    cho trường hợp Bán hầm nổi (mode='ban_ham', above_g > 0.05m). Trả về None nếu không có phần nổi.
    """
    stories = project_info.stories
    if not stories:
        return None
    above_g = (
        float(project_info.get_basement_above_ground_m())
        if hasattr(project_info, "get_basement_above_ground_m")
        else 0.0
    )
    if above_g <= 0.05:
        return None

    w0_kN_m2 = WIND_ZONES_W0_DAN_M2[project_info.wind_zone] / 100.0
    w3s_10 = w0_kN_m2 * WIND_CONVERSION_20Y_TO_10Y
    gamma_n = IMPORTANCE_FACTORS.get(project_info.importance_class, 1.0)
    total_h = round(above_g + project_info.total_height_m + max(0.0, float(parapet_height_m)), 2)
    if direction.upper() == "Y":
        width_b = project_info.grid.total_width_m
        depth_d = project_info.grid.total_length_m
    else:
        width_b = project_info.grid.total_length_m
        depth_d = project_info.grid.total_width_m

    c_d, c_e = calc_aerodynamic_coeffs(total_h, depth_d)
    k_h = calc_k_ze(total_h, project_info.terrain_category)
    z_top_bm = round(above_g, 2)
    ze = calc_equivalent_height_ze(z_top_bm, total_h, width_b)
    k_ze = calc_k_ze(ze, project_info.terrain_category)

    h_below = 0.5 * above_g
    h_above = 0.5 * float(stories[0].height_m)
    h_trib = round(h_below + h_above, 3)

    wk_windward = round(w3s_10 * k_ze * c_d * gust_factor_Gf, 4)
    wk_leeward = round(w3s_10 * k_h * abs(c_e) * gust_factor_Gf, 4)

    side_exp = str(getattr(project_info, "wind_side_exposure", "Độc lập (không che chắn)") or "Độc lập (không che chắn)")
    nb_h = max(0.0, float(getattr(project_info, "wind_neighbor_height_m", 0.0) or 0.0))
    r_cov = 0.0
    s_note = ""
    if direction.upper() == "X" and nb_h > 1e-4 and side_exp in ("Liền kề 1 bên", "Liền kề 2 bên") and h_trib > 1e-6:
        z_bot = z_top_bm - h_below
        z_top = z_top_bm + h_above
        h_cov = max(0.0, min(z_top, nb_h) - z_bot)
        r_cov = round(min(1.0, h_cov / h_trib), 3)
        if side_exp == "Liền kề 2 bên":
            wk_windward = round(wk_windward * (1.0 - r_cov), 4)
            wk_leeward = round(wk_leeward * (1.0 - r_cov), 4)
            s_note = f"Che 2 bên {int(round(r_cov * 100))}% (nhà bên {nb_h:.1f}m)" if r_cov > 1e-3 else "Vượt trên nhà bên (100%)"
        else:
            wk_leeward = round(wk_leeward * (1.0 - r_cov), 4)
            s_note = f"Che hút 1 bên {int(round(r_cov * 100))}% (đẩy 100%)" if r_cov > 1e-3 else "Vượt trên nhà bên (100%)"

    wk_total = wk_windward + wk_leeward
    wd_total = round(wk_total * WIND_GAMMA_F * gamma_n, 4)
    force_k = round(wk_total * width_b * h_trib, 2)
    force_d = round(wd_total * width_b * h_trib, 2)
    return StoryWindLoad(
        story_name="Nắp Bán hầm (±0.00)",
        elevation_m=z_top_bm,
        ze_m=round(ze, 2),
        k_ze=k_ze,
        c_windward=c_d,
        c_leeward=c_e,
        wk_windward_kN_m2=wk_windward,
        wk_leeward_kN_m2=wk_leeward,
        wd_total_kN_m2=wd_total,
        tributary_height_m=h_trib,
        force_k_kN=force_k,
        force_d_kN=force_d,
        k_h=k_h,
        shielded_ratio=r_cov,
        shielded_note=s_note,
        effective_width_b_m=round(float(width_b), 3),
    )