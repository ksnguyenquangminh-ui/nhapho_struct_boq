"""Tính toán Chiếu sáng theo phương pháp Hệ số sử dụng (Lumen Method — TCVN 7114-1:2008).

Xuất đầy đủ lưới tọa độ đèn đều đẹp và công tắc (1 chiều / đảo chiều cầu thang) cho bản vẽ 2D/DXF.
"""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from core.mep.mep_models import (
    LightFixturePoint,
    MEPProjectInput,
    MEPRoomSpec,
    RoomLightingResult,
    SwitchPoint,
)

# Chuẩn độ rọi & loại đèn mặc định theo TCVN 7114-1:2008 cho công trình dân dụng
ROOM_LIGHTING_STANDARDS: Dict[str, Dict[str, object]] = {
    "living": {
        "target_lux": 200.0,
        "luminaire": "LED Downlight âm trần 12W",
        "power_w": 12.0,
        "lumen": 1080.0,
        "wp_h_m": 0.80,
        "mf": 0.80,
    },
    "kitchen": {
        "target_lux": 300.0,
        "luminaire": "LED Downlight / Panel 18W",
        "power_w": 18.0,
        "lumen": 1700.0,
        "wp_h_m": 0.85,
        "mf": 0.78,
    },
    "bedroom": {
        "target_lux": 150.0,
        "luminaire": "LED Downlight âm trần 9W",
        "power_w": 9.0,
        "lumen": 850.0,
        "wp_h_m": 0.80,
        "mf": 0.80,
    },
    "wc": {
        "target_lux": 150.0,
        "luminaire": "LED Ốp trần chống ẩm IP44 12W",
        "power_w": 12.0,
        "lumen": 1050.0,
        "wp_h_m": 0.80,
        "mf": 0.72,
    },
    "stair_hall": {
        "target_lux": 100.0,
        "luminaire": "LED Ốp trần / Gắn tường 9W",
        "power_w": 9.0,
        "lumen": 850.0,
        "wp_h_m": 0.0,
        "mf": 0.80,
    },
    "balcony": {
        "target_lux": 75.0,
        "luminaire": "LED Chống ẩm IP65 9W",
        "power_w": 9.0,
        "lumen": 800.0,
        "wp_h_m": 0.0,
        "mf": 0.70,
    },
    "rooftop": {
        "target_lux": 50.0,
        "luminaire": "LED Chống nước IP65 18W",
        "power_w": 18.0,
        "lumen": 1650.0,
        "wp_h_m": 0.0,
        "mf": 0.70,
    },
    "basement_garage": {
        "target_lux": 100.0,
        "luminaire": "LED Tuýp chống ẩm IP65 18W",
        "power_w": 18.0,
        "lumen": 1800.0,
        "wp_h_m": 0.0,
        "mf": 0.70,
    },
    "study": {
        "target_lux": 300.0,
        "luminaire": "LED Panel 18W (CRI ≥ 85)",
        "power_w": 18.0,
        "lumen": 1700.0,
        "wp_h_m": 0.80,
        "mf": 0.80,
    },
}

# Đường cong Hệ số sử dụng UF theo Chỉ số phòng RI (phản xạ trần/tường/sàn 70/50/20 cho đèn LED tán xạ)
_UF_TABLE: List[Tuple[float, float]] = [
    (0.6, 0.44),
    (0.8, 0.50),
    (1.0, 0.55),
    (1.25, 0.59),
    (1.5, 0.62),
    (2.0, 0.66),
    (2.5, 0.69),
    (3.0, 0.71),
    (4.0, 0.73),
    (5.0, 0.75),
]


def _interp_uf(ri: float) -> float:
    if ri <= _UF_TABLE[0][0]:
        return _UF_TABLE[0][1]
    if ri >= _UF_TABLE[-1][0]:
        return _UF_TABLE[-1][1]
    for i in range(len(_UF_TABLE) - 1):
        r0, u0 = _UF_TABLE[i]
        r1, u1 = _UF_TABLE[i + 1]
        if r0 <= ri <= r1:
            t = (ri - r0) / max(r1 - r0, 1e-9)
            return round(u0 + t * (u1 - u0), 3)
    return 0.62


def _choose_fixture_grid(width_m: float, length_m: float, n_min: int) -> Tuple[int, int]:
    """Chọn lưới (n_cols theo X, n_rows theo Y) cân đối hình học sao cho n_cols * n_rows >= n_min."""
    if n_min <= 1:
        return 1, 1
    aspect = max(0.2, length_m / max(width_m, 0.5))
    best_pair = (1, n_min)
    best_score = 1e9
    max_side = max(2, int(math.ceil(math.sqrt(n_min * max(aspect, 1.0 / aspect)))) + 2)
    for nx in range(1, max_side + 1):
        ny = int(math.ceil(n_min / nx))
        total = nx * ny
        # Phạt nhẹ nếu thừa đèn quá nhiều hoặc tỉ lệ lưới lệch hình dạng phòng
        spacing_x = width_m / nx
        spacing_y = length_m / ny
        ratio_pen = abs(math.log(max(spacing_x, 0.1) / max(spacing_y, 0.1)))
        waste_pen = (total - n_min) * 0.35
        score = ratio_pen + waste_pen
        if score < best_score:
            best_score = score
            best_pair = (nx, ny)
    return best_pair


def design_room_lighting(room: MEPRoomSpec) -> RoomLightingResult:
    """Tính toán chiếu sáng cho 1 phòng theo phương pháp Lumen (TCVN 7114-1:2008)."""
    spec = ROOM_LIGHTING_STANDARDS.get(room.room_type, ROOM_LIGHTING_STANDARDS["bedroom"])
    target_lux = float(spec["target_lux"])
    lum_name = str(spec["luminaire"])
    p_unit = float(spec["power_w"])
    phi_unit = float(spec["lumen"])
    wp_h = float(spec["wp_h_m"])
    mf = float(spec["mf"])

    a = room.width_m
    b = room.length_m
    area = room.area_m2
    hm = max(0.8, room.ceiling_h_m - wp_h)
    ri = round((a * b) / max(hm * (a + b), 1e-6), 3)
    uf = _interp_uf(ri)

    n_req = max(1, int(math.ceil((target_lux * area) / max(phi_unit * uf * mf, 1e-6))))
    if area >= 12.0 and n_req < 2:
        n_req = 2

    n_cols, n_rows = _choose_fixture_grid(a, b, n_req)
    n_total = n_cols * n_rows
    achieved_lux = round((n_total * phi_unit * uf * mf) / max(area, 1e-6), 1)
    total_w = round(n_total * p_unit, 1)
    p_density = round(total_w / max(area, 1e-6), 2)

    fixtures: List[LightFixturePoint] = []
    idx = 0
    for iy in range(n_rows):
        for ix in range(n_cols):
            idx += 1
            fx = round(room.x0_m + (ix + 0.5) * a / n_cols, 3)
            fy = round(room.y0_m + (iy + 0.5) * b / n_rows, 3)
            fixtures.append(
                LightFixturePoint(
                    fixture_id=f"L-{room.room_id}-{idx}",
                    room_id=room.room_id,
                    story_index=room.story_index,
                    x_m=fx,
                    y_m=fy,
                    fixture_type=lum_name,
                    power_w=p_unit,
                    lumen_lm=phi_unit,
                )
            )

    switches: List[SwitchPoint] = []
    if room.room_type == "stair_hall":
        # Công tắc đảo chiều (2 chiều) ở 2 đầu sảnh thang
        switches.append(
            SwitchPoint(
                switch_id=f"SW-{room.room_id}-1",
                room_id=room.room_id,
                story_index=room.story_index,
                x_m=round(room.x0_m + 0.25, 3),
                y_m=round(room.y0_m + 0.30, 3),
                switch_type="dao_chieu",
            )
        )
        switches.append(
            SwitchPoint(
                switch_id=f"SW-{room.room_id}-2",
                room_id=room.room_id,
                story_index=room.story_index,
                x_m=round(room.x0_m + 0.25, 3),
                y_m=round(room.y1_m - 0.30, 3),
                switch_type="dao_chieu",
            )
        )
    else:
        sw_type = "2_gang" if n_total >= 4 else "1_chieu"
        switches.append(
            SwitchPoint(
                switch_id=f"SW-{room.room_id}-1",
                room_id=room.room_id,
                story_index=room.story_index,
                x_m=round(room.x0_m + 0.25, 3),
                y_m=round(room.y0_m + 0.30, 3),
                switch_type=sw_type,
            )
        )

    return RoomLightingResult(
        room_id=room.room_id,
        story_index=room.story_index,
        story_name=room.story_name,
        room_type=room.room_type,
        label=room.label,
        area_m2=area,
        target_lux=target_lux,
        achieved_lux=achieved_lux,
        luminaire_name=lum_name,
        power_per_unit_w=p_unit,
        lumen_per_unit=phi_unit,
        n_rows=n_rows,
        n_cols=n_cols,
        num_fixtures=n_total,
        total_power_w=total_w,
        power_density_w_m2=p_density,
        room_index_ri=ri,
        uf=uf,
        mf=mf,
        compliant=bool(achieved_lux >= target_lux - 1e-6),
        fixtures=fixtures,
        switches=switches,
    )


def design_building_lighting(mep_input: MEPProjectInput) -> List[RoomLightingResult]:
    """Tính toán chiếu sáng toàn bộ các phòng của công trình."""
    return [design_room_lighting(r) for r in mep_input.rooms]
