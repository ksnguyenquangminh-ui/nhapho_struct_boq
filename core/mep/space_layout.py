"""Tự động dựng mặt bằng công năng phòng & vị trí trục kỹ thuật MEP (chạy độc lập hoặc kế thừa từ Kết cấu).

Cam kết chỉ đọc (read-only) đối với ProjectInfo — tuyệt đối không làm thay đổi struct_sig/model_sig Kết cấu.
"""

from __future__ import annotations

import copy
import hashlib
import json
from typing import Any, Dict, List, Optional, Tuple

from core.mep.mep_equipment_catalog import default_electrical_devices_for_room, sync_room_flags_from_electrical_devices
from core.mep.mep_models import MEPProjectInput, MEPRiserNode, MEPRoomSpec
from core.room_function_catalog import (
    ROOM_FUNCTION_CATALOG,
    get_room_function_spec,
    infer_default_bay_function,
)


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
    n_st = max(1, min(12, int(num_stories)))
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


def _extract_structure_walls_readonly(info: Any) -> List[Dict[str, Any]]:
    """Đọc thuần danh sách đoạn tường bao & tường ngăn từ ProjectInfo (tuyệt đối không mutate info)."""
    walls_out: List[Dict[str, Any]] = []
    grid = getattr(info, "grid", None)
    xs = [float(v) for v in (getattr(grid, "x_coords_m", None) or [0.0, 5.0])]
    ys = [float(v) for v in (getattr(grid, "y_coords_m", None) or [0.0, 4.0, 8.0, 12.0, 16.0])]
    x_labels = list(getattr(grid, "x_labels", None) or [str(i + 1) for i in range(len(xs))])
    y_labels = list(getattr(grid, "y_labels", None) or [chr(65 + i) for i in range(len(ys))])
    x_idx_map = {str(lbl): idx for idx, lbl in enumerate(x_labels)}
    y_idx_map = {str(lbl): idx for idx, lbl in enumerate(y_labels)}

    stories = list(getattr(info, "stories", None) or [])
    for s_idx, st_cfg in enumerate(stories):
        for w in (getattr(st_cfg, "walls", None) or []):
            th = int(getattr(w, "thickness_mm", 0) or 0)
            if th <= 0:
                continue
            d = str(getattr(w, "direction", "X") or "X").upper()
            ax = str(getattr(w, "axis_label", "") or "")
            sp_i = int(getattr(w, "span_index", 0) or 0)
            if d == "X":
                iy = y_idx_map.get(ax, 0)
                if 0 <= sp_i < len(xs) - 1 and 0 <= iy < len(ys):
                    x0, y0, x1, y1 = xs[sp_i], ys[iy], xs[sp_i + 1], ys[iy]
                else:
                    continue
            else:
                ix = x_idx_map.get(ax, 0)
                if 0 <= ix < len(xs) and 0 <= sp_i < len(ys) - 1:
                    x0, y0, x1, y1 = xs[ix], ys[sp_i], xs[ix], ys[sp_i + 1]
                else:
                    continue
            walls_out.append(
                {
                    "story_index": s_idx,
                    "kind": "beam_wall",
                    "x0_m": round(x0, 3),
                    "y0_m": round(y0, 3),
                    "x1_m": round(x1, 3),
                    "y1_m": round(y1, 3),
                    "thickness_mm": th,
                    "opening_ratio": round(float(getattr(w, "opening_ratio", 0.0) or 0.0), 2),
                }
            )
        for pw in (getattr(st_cfg, "slab_partition_walls", None) or []):
            bk = str(getattr(pw, "bay_key", "0-0") or "0-0")
            try:
                ix_p, iy_p = (int(v) for v in bk.split("-"))
            except ValueError:
                continue
            if not (0 <= ix_p < len(xs) - 1 and 0 <= iy_p < len(ys) - 1):
                continue
            ori = str(getattr(pw, "orientation", "X") or "X").upper()
            off = max(0.15, min(0.85, float(getattr(pw, "offset_ratio", 0.5) or 0.5)))
            bx0, bx1 = xs[ix_p], xs[ix_p + 1]
            by0, by1 = ys[iy_p], ys[iy_p + 1]
            if ori == "X":
                yy = by0 + off * (by1 - by0)
                x0, y0, x1, y1 = bx0, yy, bx1, yy
            else:
                xx = bx0 + off * (bx1 - bx0)
                x0, y0, x1, y1 = xx, by0, xx, by1
            walls_out.append(
                {
                    "story_index": s_idx,
                    "kind": "partition_wall",
                    "bay_key": bk,
                    "name": str(getattr(pw, "name", "Tường ngăn") or "Tường ngăn"),
                    "x0_m": round(x0, 3),
                    "y0_m": round(y0, 3),
                    "x1_m": round(x1, 3),
                    "y1_m": round(y1, 3),
                    "thickness_mm": int(getattr(pw, "thickness_mm", 100) or 100),
                }
            )
    return walls_out


def compute_structure_mep_sync_sig(info: Any) -> str:
    """Tính chữ ký hình học & công năng thuần chỉ đọc từ ProjectInfo để phát hiện thay đổi khi đồng bộ MEP."""
    grid = getattr(info, "grid", None)
    soil = getattr(info, "soil", None)
    flay = getattr(soil, "foundation_layout", None)
    gslab = flay.get("ground_floor_slab") if isinstance(flay, dict) else None
    stories = list(getattr(info, "stories", None) or [])
    sw = getattr(info, "stairwell", None)
    bm = getattr(info, "basement", None)
    ev = getattr(info, "elevator", None)

    payload = {
        "proj": str(getattr(info, "project_name", "") or ""),
        "xs": [round(float(v), 3) for v in (getattr(grid, "x_coords_m", None) or [0.0, 5.0])],
        "ys": [round(float(v), 3) for v in (getattr(grid, "y_coords_m", None) or [0.0, 16.0])],
        "gslab_modes": dict(gslab.get("bay_modes") or {}) if isinstance(gslab, dict) else {},
        "gslab_funcs": dict(gslab.get("bay_functions") or {}) if isinstance(gslab, dict) else {},
        "stories": [
            {
                "name": str(getattr(s, "name", "")),
                "h": round(float(getattr(s, "height_m", 3.3) or 3.3), 3),
                "is_roof": bool(getattr(s, "is_roof", False)),
                "modes": dict(getattr(s, "bay_modes", None) or {}),
                "funcs": dict(getattr(s, "bay_functions", None) or {}),
                "n_walls": sum(1 for w in (getattr(s, "walls", None) or []) if int(getattr(w, "thickness_mm", 0) or 0) > 0),
                "n_pw": len(getattr(s, "slab_partition_walls", None) or []),
            }
            for s in stories
        ],
        "stair": (bool(getattr(sw, "enabled", False)), int(getattr(sw, "bay_ix", 0)), int(getattr(sw, "bay_iy", 1))) if sw else None,
        "bm": (bool(getattr(bm, "enabled", False)), round(float(getattr(bm, "depth_m", 2.6) or 2.6), 2)) if bm else None,
        "ev": bool(getattr(ev, "enabled", False)) if ev else False,
    }
    raw = json.dumps(payload, sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _build_rooms_from_structure_bays(
    xs: List[float],
    ys: List[float],
    heights: List[float],
    stories: List[Any],
    gslab_cfg: Optional[Dict[str, Any]],
    has_basement: bool,
    basement_depth_m: float,
    beam_h_m: float,
    stair_bay: Optional[Tuple[int, int]],
) -> List[MEPRoomSpec]:
    """Dựng danh sách phòng MEP đúng 1–1 theo từng ô lưới trục & `bay_functions` của Sơ bộ toàn nhà."""
    rooms: List[MEPRoomSpec] = []
    n_x = max(1, len(xs) - 1)
    n_y = max(1, len(ys) - 1)
    n_st = len(heights)
    width_m = xs[-1] - xs[0]
    length_m = ys[-1] - ys[0]

    if has_basement:
        rm_bm = MEPRoomSpec(
            room_id="BM-GARA",
            story_index=-1,
            story_name="Tầng hầm",
            room_type="basement_garage",
            label="Gara & Kỹ thuật Tầng hầm",
            x0_m=0.0,
            y0_m=0.0,
            x1_m=round(width_m, 2),
            y1_m=round(length_m, 2),
            ceiling_h_m=round(max(2.2, basement_depth_m - beam_h_m), 2),
            is_wet_zone=True,
            fixtures={"floor_drain": 2, "bibcock": 1},
            bay_key="BM-ALL",
        )
        rm_bm.electrical_devices = default_electrical_devices_for_room(rm_bm)
        rooms.append(rm_bm)

    g_modes = (gslab_cfg.get("bay_modes") or {}) if isinstance(gslab_cfg, dict) else {}
    g_funcs = (gslab_cfg.get("bay_functions") or {}) if isinstance(gslab_cfg, dict) else {}

    for s_idx, h_story in enumerate(heights):
        s_name = _default_story_name(s_idx, n_st)
        ceil_h = round(max(2.4, float(h_story) - beam_h_m), 2)
        tag = f"T{s_idx + 1}"

        # Tầng 1 đọc từ ground_floor_slab; Tầng 2..N đọc từ stories[s_idx - 1] (Sàn Tầng 2..N)
        if s_idx == 0:
            src_modes = g_modes
            src_funcs = g_funcs
            is_roof_fl = False
        else:
            st_ref = stories[s_idx - 1] if (s_idx - 1) < len(stories) else (stories[-1] if stories else None)
            src_modes = (getattr(st_ref, "bay_modes", None) or {}) if st_ref is not None else {}
            src_funcs = (getattr(st_ref, "bay_functions", None) or {}) if st_ref is not None else {}
            is_roof_fl = bool(getattr(st_ref, "is_roof", False)) if st_ref is not None else False

        for ix in range(n_x):
            for iy in range(n_y):
                kb = f"{ix}-{iy}"
                mode_b = str(src_modes.get(kb, "Sàn chính") or "Sàn chính")
                fn_key = str(src_funcs.get(kb, "") or "")
                if fn_key not in ROOM_FUNCTION_CATALOG:
                    fn_key = infer_default_bay_function(
                        story_index=(-1 if s_idx == 0 else s_idx),
                        num_stories=n_st,
                        ix=ix,
                        iy=iy,
                        n_x=n_x,
                        n_y=n_y,
                        bay_mode=mode_b,
                        is_roof=is_roof_fl,
                        stair_bay=stair_bay,
                    )
                if mode_b == "Trống" or fn_key == "thong_tang":
                    continue

                bx0 = round(xs[ix] - xs[0], 2)
                bx1 = round(xs[ix + 1] - xs[0], 2)
                by0 = round(ys[iy] - ys[0], 2)
                by1 = round(ys[iy + 1] - ys[0], 2)
                bw = max(0.8, bx1 - bx0)
                bl = max(0.8, by1 - by0)
                spec = get_room_function_spec(fn_key)

                # Ô ghép Cầu thang + WC -> tự động tách thành 2 phòng thực tế đặt cạnh nhau
                if spec.mep_room_type == "stair_wc_split" and bw >= 2.8:
                    wc_w = round(max(1.4, min(2.1, bw * 0.36)), 2)
                    x_split = round(bx1 - wc_w, 2)
                    rm_st = MEPRoomSpec(
                        room_id=f"{tag}-THANG-{ix}{iy}",
                        story_index=s_idx,
                        story_name=s_name,
                        room_type="stair_hall",
                        label=f"Sảnh thang {tag}",
                        x0_m=bx0,
                        y0_m=by0,
                        x1_m=x_split,
                        y1_m=by1,
                        ceiling_h_m=ceil_h,
                        is_wet_zone=False,
                        bay_key=f"{kb}:stair",
                    )
                    rm_st.electrical_devices = default_electrical_devices_for_room(rm_st)
                    rooms.append(rm_st)

                    is_t1 = (s_idx == 0)
                    wc_fx = {"wc": 1, "lavabo": 1, "floor_drain": 1, "bibcock": 1} if is_t1 else {"wc": 1, "lavabo": 1, "shower": 1, "floor_drain": 1}
                    rm_wc = MEPRoomSpec(
                        room_id=f"{tag}-WC-{ix}{iy}",
                        story_index=s_idx,
                        story_name=s_name,
                        room_type="wc",
                        label=f"WC {tag}",
                        x0_m=x_split,
                        y0_m=by0,
                        x1_m=bx1,
                        y1_m=by1,
                        ceiling_h_m=min(2.6, ceil_h),
                        has_water_heater=(not is_t1),
                        is_wet_zone=True,
                        fixtures=wc_fx,
                        bay_key=f"{kb}:wc",
                    )
                    rm_wc.electrical_devices = default_electrical_devices_for_room(rm_wc)
                    rooms.append(rm_wc)
                    continue

                mep_rt = spec.mep_room_type if spec.mep_room_type != "stair_wc_split" else "stair_hall"
                area = bw * bl
                rm = MEPRoomSpec(
                    room_id=f"{tag}-O{ix + 1}{iy + 1}",
                    story_index=s_idx,
                    story_name=s_name,
                    room_type=mep_rt,
                    label=f"{spec.label} ({tag})",
                    x0_m=bx0,
                    y0_m=by0,
                    x1_m=bx1,
                    y1_m=by1,
                    ceiling_h_m=min(2.6, ceil_h) if mep_rt == "wc" else ceil_h,
                    has_ac=bool(spec.default_ac),
                    ac_btu=_recommend_ac_btu(area) if spec.default_ac else 0,
                    has_water_heater=bool(spec.default_water_heater),
                    has_induction_cooker=bool(spec.default_induction_cooker),
                    has_washing_machine=bool(spec.default_washing_machine),
                    is_wet_zone=bool(spec.is_wet_zone),
                    fixtures=spec.fixtures_dict(),
                    bay_key=kb,
                )
                rm.electrical_devices = default_electrical_devices_for_room(rm)
                rooms.append(rm)

    return rooms


def build_mep_input_from_project(
    info: Any,
    voltage_mode: str = "auto",
    soil_resistivity_ohm_m: float = 80.0,
    occupants: Optional[int] = None,
) -> MEPProjectInput:
    """Kế thừa 1 chạm lưới trục, chiều cao tầng, công năng từng ô sàn & tường từ ProjectInfo (100% chỉ đọc)."""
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
    flay = getattr(soil, "foundation_layout", None)
    gslab_cfg = flay.get("ground_floor_slab") if isinstance(flay, dict) else None

    sw = getattr(info, "stairwell", None)
    stair_bay = (
        (int(getattr(sw, "bay_ix", 0)), int(getattr(sw, "bay_iy", 1)))
        if (sw is not None and bool(getattr(sw, "enabled", False)))
        else None
    )

    rooms = _build_rooms_from_structure_bays(
        xs=xs,
        ys=ys,
        heights=heights,
        stories=stories,
        gslab_cfg=gslab_cfg,
        has_basement=has_basement,
        basement_depth_m=bm_depth,
        beam_h_m=beam_h_m,
        stair_bay=stair_bay,
    )
    if not rooms:
        rooms = _build_townhouse_rooms(
            width_m=width_m,
            length_m=length_m,
            story_heights_m=heights,
            has_basement=has_basement,
            basement_depth_m=bm_depth,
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
    wall_segs = _extract_structure_walls_readonly(info)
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
        wall_segments=wall_segs,
        struct_sync_sig=compute_structure_mep_sync_sig(info),
    )


def smart_sync_mep_input_from_project(
    info: Any,
    existing: Optional[MEPProjectInput],
) -> MEPProjectInput:
    """Nạp đồng bộ thông minh từ Sơ bộ toàn nhà: cập nhật hình học/công năng/tường nhưng giữ thiết bị tùy biến ở các ô không đổi."""
    fresh = build_mep_input_from_project(
        info,
        voltage_mode=getattr(existing, "voltage_mode", "auto") if existing else "auto",
        soil_resistivity_ohm_m=float(getattr(existing, "soil_resistivity_ohm_m", 80.0)) if existing else 80.0,
        occupants=getattr(existing, "occupants", None) if existing else None,
    )
    if existing is None:
        return fresh

    fresh.has_solar_water_heater = bool(existing.has_solar_water_heater)
    fresh.has_booster_pump = bool(existing.has_booster_pump)
    old_by_key = {
        (r.story_index, r.bay_key): r
        for r in existing.rooms
        if getattr(r, "bay_key", "")
    }
    for rm in fresh.rooms:
        old_r = old_by_key.get((rm.story_index, rm.bay_key))
        if old_r is not None and old_r.room_type == rm.room_type:
            if old_r.electrical_devices:
                rm.electrical_devices = copy.deepcopy(old_r.electrical_devices)
                sync_room_flags_from_electrical_devices(rm)
            if old_r.fixtures:
                rm.fixtures = copy.deepcopy(old_r.fixtures)
            if old_r.custom_placements:
                rm.custom_placements = copy.deepcopy(old_r.custom_placements)
    return fresh
