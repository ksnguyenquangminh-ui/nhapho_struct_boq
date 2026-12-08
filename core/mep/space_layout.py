"""Tự động dựng mặt bằng công năng phòng & vị trí trục kỹ thuật MEP (chạy độc lập hoặc kế thừa từ Kết cấu).

Cam kết chỉ đọc (read-only) đối với ProjectInfo — tuyệt đối không làm thay đổi struct_sig/model_sig Kết cấu.
"""

from __future__ import annotations

from typing import Any, List, Optional, Tuple

from core.mep.mep_models import MEPProjectInput, MEPRiserNode, MEPRoomSpec


def _recommend_ac_btu(area_m2: float) -> int:
    """Tính sơ bộ công suất điều hòa cục bộ theo diện tích phòng (650 BTU/m²)."""
    need = area_m2 * 650.0
    if need <= 9_500.0:
        return 9_000
    if need <= 13_000.0:
        return 12_000
    if need <= 19_000.0:
        return 18_000
    return 24_000


def _default_story_name(story_index: int, num_stories: int) -> str:
    if story_index == -1:
        return "Tầng hầm"
    if story_index == 0:
        return "Tầng 1 (Trệt)"
    if story_index == num_stories - 1 and num_stories >= 3:
        return f"Tầng {story_index + 1} (Tum / Sân thượng)"
    return f"Tầng {story_index + 1}"


def _build_townhouse_rooms(
    width_m: float,
    length_m: float,
    story_heights_m: List[float],
    has_basement: bool = False,
    basement_depth_m: float = 2.6,
    stair_y_range: Optional[Tuple[float, float]] = None,
    beam_h_m: float = 0.40,
) -> List[MEPRoomSpec]:
    """Sinh bố cục phòng điển hình chuẩn Nhà phố Việt Nam theo kích thước B x L và số tầng."""
    rooms: List[MEPRoomSpec] = []
    num_stories = len(story_heights_m)

    # Phân vùng dọc theo trục Y: [0 .. y_front] (Phòng trước) | [y_front .. y_mid] (Cầu thang + WC) | [y_mid .. L] (Phòng sau)
    if stair_y_range is not None and 1.5 < stair_y_range[0] < stair_y_range[1] < length_m - 1.5:
        y_front = round(float(stair_y_range[0]), 2)
        y_mid = round(float(stair_y_range[1]), 2)
    else:
        y_front = round(length_m * 0.40, 2)
        y_mid = round(min(length_m - 2.5, y_front + max(2.8, min(4.2, length_m * 0.22))), 2)

    wc_w = round(max(1.4, min(2.2, width_m * 0.36)), 2)
    x_wc0 = round(width_m - wc_w, 2)

    if has_basement:
        rooms.append(
            MEPRoomSpec(
                room_id="BM-GARA",
                story_index=-1,
                story_name="Tầng hầm",
                room_type="basement_garage",
                label="Gara & Kỹ thuật Tầng hầm",
                x0_m=0.0,
                y0_m=0.0,
                x1_m=width_m,
                y1_m=length_m,
                ceiling_h_m=round(max(2.2, basement_depth_m - beam_h_m), 2),
                is_wet_zone=True,
                fixtures={"floor_drain": 2, "bibcock": 1},
            )
        )

    for s_idx, h_story in enumerate(story_heights_m):
        s_name = _default_story_name(s_idx, num_stories)
        ceil_h = round(max(2.4, float(h_story) - beam_h_m), 2)
        tag = f"T{s_idx + 1}"

        if s_idx == 0:
            # Tầng 1: Phòng khách (trước) + Cầu thang/WC chung (giữa) + Bếp & Ăn (sau)
            living_area = width_m * y_front
            rooms.append(
                MEPRoomSpec(
                    room_id=f"{tag}-PK",
                    story_index=s_idx,
                    story_name=s_name,
                    room_type="living",
                    label="Phòng khách",
                    x0_m=0.0,
                    y0_m=0.0,
                    x1_m=width_m,
                    y1_m=y_front,
                    ceiling_h_m=ceil_h,
                    has_ac=True,
                    ac_btu=_recommend_ac_btu(living_area),
                )
            )
            rooms.append(
                MEPRoomSpec(
                    room_id=f"{tag}-THANG",
                    story_index=s_idx,
                    story_name=s_name,
                    room_type="stair_hall",
                    label="Sảnh thang T1",
                    x0_m=0.0,
                    y0_m=y_front,
                    x1_m=x_wc0,
                    y1_m=y_mid,
                    ceiling_h_m=ceil_h,
                )
            )
            rooms.append(
                MEPRoomSpec(
                    room_id=f"{tag}-WC",
                    story_index=s_idx,
                    story_name=s_name,
                    room_type="wc",
                    label="WC Tầng 1",
                    x0_m=x_wc0,
                    y0_m=y_front,
                    x1_m=width_m,
                    y1_m=y_mid,
                    ceiling_h_m=min(2.6, ceil_h),
                    has_water_heater=False,
                    is_wet_zone=True,
                    fixtures={"wc": 1, "lavabo": 1, "floor_drain": 1, "bibcock": 1},
                )
            )
            rooms.append(
                MEPRoomSpec(
                    room_id=f"{tag}-BEP",
                    story_index=s_idx,
                    story_name=s_name,
                    room_type="kitchen",
                    label="Phòng Bếp & Ăn",
                    x0_m=0.0,
                    y0_m=y_mid,
                    x1_m=width_m,
                    y1_m=length_m,
                    ceiling_h_m=ceil_h,
                    has_induction_cooker=True,
                    is_wet_zone=True,
                    fixtures={"kitchen_sink": 1, "floor_drain": 1},
                )
            )
        elif s_idx == num_stories - 1 and num_stories >= 3:
            # Tầng tum / sân thượng: Sân thượng trước + Sảnh thang + Khu giặt/WC + Phòng thờ/Làm việc sau
            rooms.append(
                MEPRoomSpec(
                    room_id=f"{tag}-ST",
                    story_index=s_idx,
                    story_name=s_name,
                    room_type="rooftop",
                    label="Sân thượng trước",
                    x0_m=0.0,
                    y0_m=0.0,
                    x1_m=width_m,
                    y1_m=y_front,
                    ceiling_h_m=ceil_h,
                    is_wet_zone=True,
                    fixtures={"floor_drain": 2, "bibcock": 1},
                )
            )
            rooms.append(
                MEPRoomSpec(
                    room_id=f"{tag}-THANG",
                    story_index=s_idx,
                    story_name=s_name,
                    room_type="stair_hall",
                    label=f"Sảnh thang {tag}",
                    x0_m=0.0,
                    y0_m=y_front,
                    x1_m=x_wc0,
                    y1_m=y_mid,
                    ceiling_h_m=ceil_h,
                )
            )
            rooms.append(
                MEPRoomSpec(
                    room_id=f"{tag}-GIAT",
                    story_index=s_idx,
                    story_name=s_name,
                    room_type="wc",
                    label="WC & Khu giặt phơi",
                    x0_m=x_wc0,
                    y0_m=y_front,
                    x1_m=width_m,
                    y1_m=y_mid,
                    ceiling_h_m=min(2.6, ceil_h),
                    has_water_heater=True,
                    has_washing_machine=True,
                    is_wet_zone=True,
                    fixtures={"wc": 1, "lavabo": 1, "washing_machine": 1, "floor_drain": 1},
                )
            )
            study_area = width_m * (length_m - y_mid)
            rooms.append(
                MEPRoomSpec(
                    room_id=f"{tag}-PT",
                    story_index=s_idx,
                    story_name=s_name,
                    room_type="study",
                    label="Phòng thờ / Làm việc",
                    x0_m=0.0,
                    y0_m=y_mid,
                    x1_m=width_m,
                    y1_m=length_m,
                    ceiling_h_m=ceil_h,
                    has_ac=True,
                    ac_btu=_recommend_ac_btu(study_area),
                )
            )
        else:
            # Tầng điển hình: Ban công trước (1.2m) + PN trước + Sảnh thang + WC (nóng lạnh) + PN sau
            bc_d = 1.2 if y_front >= 4.2 else 0.0
            if bc_d > 0.0:
                rooms.append(
                    MEPRoomSpec(
                        room_id=f"{tag}-BC",
                        story_index=s_idx,
                        story_name=s_name,
                        room_type="balcony",
                        label=f"Ban công {tag}",
                        x0_m=0.0,
                        y0_m=0.0,
                        x1_m=width_m,
                        y1_m=bc_d,
                        ceiling_h_m=ceil_h,
                        is_wet_zone=True,
                        fixtures={"floor_drain": 1},
                    )
                )
            pn1_area = width_m * (y_front - bc_d)
            rooms.append(
                MEPRoomSpec(
                    room_id=f"{tag}-PN1",
                    story_index=s_idx,
                    story_name=s_name,
                    room_type="bedroom",
                    label=f"Phòng ngủ trước {tag}",
                    x0_m=0.0,
                    y0_m=bc_d,
                    x1_m=width_m,
                    y1_m=y_front,
                    ceiling_h_m=ceil_h,
                    has_ac=True,
                    ac_btu=_recommend_ac_btu(pn1_area),
                )
            )
            rooms.append(
                MEPRoomSpec(
                    room_id=f"{tag}-THANG",
                    story_index=s_idx,
                    story_name=s_name,
                    room_type="stair_hall",
                    label=f"Sảnh thang {tag}",
                    x0_m=0.0,
                    y0_m=y_front,
                    x1_m=x_wc0,
                    y1_m=y_mid,
                    ceiling_h_m=ceil_h,
                )
            )
            rooms.append(
                MEPRoomSpec(
                    room_id=f"{tag}-WC",
                    story_index=s_idx,
                    story_name=s_name,
                    room_type="wc",
                    label=f"WC {tag}",
                    x0_m=x_wc0,
                    y0_m=y_front,
                    x1_m=width_m,
                    y1_m=y_mid,
                    ceiling_h_m=min(2.6, ceil_h),
                    has_water_heater=True,
                    is_wet_zone=True,
                    fixtures={"wc": 1, "lavabo": 1, "shower": 1, "floor_drain": 1},
                )
            )
            pn2_area = width_m * (length_m - y_mid)
            rooms.append(
                MEPRoomSpec(
                    room_id=f"{tag}-PN2",
                    story_index=s_idx,
                    story_name=s_name,
                    room_type="bedroom",
                    label=f"Phòng ngủ sau {tag}",
                    x0_m=0.0,
                    y0_m=y_mid,
                    x1_m=width_m,
                    y1_m=length_m,
                    ceiling_h_m=ceil_h,
                    has_ac=True,
                    ac_btu=_recommend_ac_btu(pn2_area),
                )
            )
    return rooms


def _build_default_riser_nodes(
    width_m: float,
    length_m: float,
    story_heights_m: List[float],
    rooms: List[MEPRoomSpec],
    has_basement: bool = False,
    basement_depth_m: float = 2.6,
) -> List[MEPRiserNode]:
    """Định vị 7 nhóm nút kỹ thuật xương sống đồng bộ theo WC/thang."""
    wc_rooms = [r for r in rooms if r.room_type == "wc"]
    if wc_rooms:
        shaft_x = round(wc_rooms[0].x1_m - 0.30, 2)
        shaft_y = round(0.5 * (wc_rooms[0].y0_m + wc_rooms[0].y1_m), 2)
    else:
        shaft_x = round(width_m - 0.35, 2)
        shaft_y = round(length_m * 0.50, 2)

    db_x = round(max(0.4, min(width_m - 0.4, 0.35)), 2)
    db_y = round(shaft_y, 2)
    roof_z = round(sum(story_heights_m), 2)
    base_z = round(-basement_depth_m if has_basement else -1.4, 2)

    nodes: List[MEPRiserNode] = [
        MEPRiserNode("MSB", 0, 0.35, 1.0, 1.5, "Tủ điện tổng MSB"),
        MEPRiserNode("WATER_SHAFT", 0, shaft_x, shaft_y, 0.0, "Hộp kỹ thuật cấp thoát nước"),
        MEPRiserNode("UNDERGROUND_TANK", -1 if has_basement else 0, round(width_m * 0.35, 2), 2.2, base_z, "Bể nước ngầm"),
        MEPRiserNode("SEPTIC_TANK", -1 if has_basement else 0, round(width_m * 0.50, 2), round(shaft_y + 1.2, 2), base_z, "Bể tự hoại 3 ngăn"),
        MEPRiserNode("ROOF_TANK", len(story_heights_m), shaft_x, shaft_y, round(roof_z + 1.0, 2), "Bồn nước mái Inox"),
        MEPRiserNode("SOLAR_HEATER", len(story_heights_m), round(max(0.8, shaft_x - 1.2), 2), shaft_y, round(roof_z + 0.8, 2), "Máy nước nóng NLMT"),
    ]
    cum_z = 0.0
    if has_basement:
        nodes.append(MEPRiserNode("DB", -1, db_x, db_y, round(-basement_depth_m + 1.5, 2), "Tủ điện DB-Hầm"))
    for s_idx, h_st in enumerate(story_heights_m):
        nodes.append(MEPRiserNode("DB", s_idx, db_x, db_y, round(cum_z + 1.5, 2), f"Tủ điện DB-T{s_idx + 1}"))
        cum_z += float(h_st)
    return nodes


def build_mep_input_standalone(
    project_name: str = "Nhà phố dân dụng 4 tầng",
    width_m: float = 5.0,
    length_m: float = 16.0,
    num_stories: int = 4,
    typical_story_h_m: float = 3.3,
    ground_story_h_m: float = 3.6,
    has_basement: bool = False,
    basement_depth_m: float = 2.6,
    has_elevator: bool = False,
    elevator_kw: float = 5.5,
    occupants: Optional[int] = None,
    voltage_mode: str = "auto",
    soil_resistivity_ohm_m: float = 80.0,
    has_lightning_protection: bool = False,
    has_solar_water_heater: bool = True,
) -> MEPProjectInput:
    """Khởi tạo MEPProjectInput chạy độc lập không cần mô hình Kết cấu."""
    n_st = max(1, min(7, int(num_stories)))
    w_m = max(3.0, float(width_m))
    l_m = max(6.0, float(length_m))
    heights = [float(ground_story_h_m)] + [float(typical_story_h_m)] * (n_st - 1)
    if n_st >= 3:
        heights[-1] = min(float(typical_story_h_m), 3.0)

    n_bays_y = max(2, min(6, int(round(l_m / 4.0))))
    step_y = round(l_m / n_bays_y, 2)
    grid_y = [round(i * step_y, 2) for i in range(n_bays_y)] + [round(l_m, 2)]
    grid_x = [0.0, round(w_m, 2)]

    rooms = _build_townhouse_rooms(
        width_m=w_m,
        length_m=l_m,
        story_heights_m=heights,
        has_basement=bool(has_basement),
        basement_depth_m=float(basement_depth_m),
    )
    risers = _build_default_riser_nodes(
        width_m=w_m,
        length_m=l_m,
        story_heights_m=heights,
        rooms=rooms,
        has_basement=bool(has_basement),
        basement_depth_m=float(basement_depth_m),
    )
    n_bedrooms = sum(1 for r in rooms if r.room_type == "bedroom")
    eff_occ = int(occupants) if occupants is not None else max(3, min(14, n_bedrooms * 2 + 2))

    return MEPProjectInput(
        project_name=project_name,
        building_profile="townhouse",
        source_mode="standalone",
        width_m=w_m,
        length_m=l_m,
        num_stories=n_st,
        story_heights_m=heights,
        has_basement=bool(has_basement),
        basement_depth_m=float(basement_depth_m),
        has_elevator=bool(has_elevator),
        elevator_kw=float(elevator_kw) if has_elevator else 0.0,
        occupants=eff_occ,
        voltage_mode=voltage_mode,
        soil_resistivity_ohm_m=float(soil_resistivity_ohm_m),
        has_lightning_protection=bool(has_lightning_protection or sum(heights) >= 15.0),
        has_solar_water_heater=bool(has_solar_water_heater),
        grid_x_m=grid_x,
        grid_y_m=grid_y,
        rooms=rooms,
        riser_nodes=risers,
    )


def build_mep_input_from_project(
    info: Any,
    voltage_mode: str = "auto",
    soil_resistivity_ohm_m: float = 80.0,
    occupants: Optional[int] = None,
) -> MEPProjectInput:
    """Kế thừa 1 chạm lưới trục, chiều cao tầng, cầu thang, hầm, thang máy từ ProjectInfo (chỉ đọc)."""
    grid = getattr(info, "grid", None)
    xs = [float(v) for v in (getattr(grid, "x_coords_m", None) or [0.0, 5.0])]
    ys = [float(v) for v in (getattr(grid, "y_coords_m", None) or [0.0, 4.0, 8.0, 12.0, 16.0])]
    width_m = round(max(3.0, xs[-1] - xs[0]), 2)
    length_m = round(max(6.0, ys[-1] - ys[0]), 2)

    stories = list(getattr(info, "stories", None) or [])
    if stories:
        heights = [round(max(2.6, float(getattr(st_cfg, "height_m", 3.3) or 3.3)), 2) for st_cfg in stories]
    else:
        n_st = max(1, int(getattr(info, "num_stories", 4) or 4))
        heights = [3.6] + [3.3] * (n_st - 1)

    bm = getattr(info, "basement", None)
    has_basement = bool(bm is not None and getattr(bm, "enabled", False))
    bm_depth = float(getattr(bm, "depth_m", 2.6) or 2.6) if has_basement else 2.6

    ev = getattr(info, "elevator", None)
    has_elevator = bool(ev is not None and getattr(ev, "enabled", False))
    ev_kw = 5.5 if has_elevator else 0.0

    pre = getattr(info, "preliminary", None)
    beam_h_m = round(float(getattr(pre, "main_beam_h_mm", 400) or 400) / 1000.0, 2)
    soil = getattr(info, "soil", None)
    fnd_depth_m = round(float(getattr(soil, "foundation_depth_m", 1.5) or 1.5), 2)

    stair_y_range: Optional[Tuple[float, float]] = None
    sw = getattr(info, "stairwell", None)
    if sw is not None and bool(getattr(sw, "enabled", False)):
        bay_iy = int(getattr(sw, "bay_iy", 1) or 0)
        if 0 <= bay_iy < len(ys) - 1:
            stair_y_range = (ys[bay_iy], ys[bay_iy + 1])

    rooms = _build_townhouse_rooms(
        width_m=width_m,
        length_m=length_m,
        story_heights_m=heights,
        has_basement=has_basement,
        basement_depth_m=bm_depth,
        stair_y_range=stair_y_range,
        beam_h_m=beam_h_m,
    )
    risers = _build_default_riser_nodes(
        width_m=width_m,
        length_m=length_m,
        story_heights_m=heights,
        rooms=rooms,
        has_basement=has_basement,
        basement_depth_m=bm_depth,
    )
    n_bedrooms = sum(1 for r in rooms if r.room_type == "bedroom")
    eff_occ = int(occupants) if occupants is not None else max(3, min(14, n_bedrooms * 2 + 2))
    proj_name = str(getattr(info, "project_name", "Nhà phố dân dụng") or "Nhà phố dân dụng")

    return MEPProjectInput(
        project_name=proj_name,
        building_profile="townhouse",
        source_mode="from_structure",
        width_m=width_m,
        length_m=length_m,
        num_stories=len(heights),
        story_heights_m=heights,
        has_basement=has_basement,
        basement_depth_m=bm_depth,
        has_elevator=has_elevator,
        elevator_kw=ev_kw,
        occupants=eff_occ,
        voltage_mode=voltage_mode,
        soil_resistivity_ohm_m=float(soil_resistivity_ohm_m),
        has_lightning_protection=bool(sum(heights) >= 15.0),
        has_solar_water_heater=True,
        structural_beam_h_m=beam_h_m,
        foundation_depth_m=fnd_depth_m,
        grid_x_m=xs,
        grid_y_m=ys,
        rooms=rooms,
        riser_nodes=risers,
    )
