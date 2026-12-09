"""Danh mục Thiết bị Điện chuẩn Nhà phố Việt Nam (thuần Python, 0 import streamlit).

Cho phép người dùng click chọn số lượng từng thiết bị cho mỗi phòng/tầng để hệ thống tính chính xác
phụ tải, phân lộ MCB/RCBO 30mA, số lượng dây dẫn và dự toán BOQ.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List


@dataclass(frozen=True)
class ElectricalDeviceSpec:
    key: str
    label: str
    group: str  # lighting | socket | appliance | dedicated
    power_w: float
    cos_phi: float = 0.90
    is_wet_rcbo: bool = False
    socket_type: str = "doi_thuong"
    mount_h_m: float = 0.40
    note: str = ""


MEP_ELECTRICAL_CATALOG: Dict[str, ElectricalDeviceSpec] = {
    # Nhóm Chiếu sáng bổ sung / trang trí
    "led_downlight_12w": ElectricalDeviceSpec("led_downlight_12w", "Đèn LED âm trần 12W", "lighting", 12.0, 0.90, False, "", 2.80, "Chiếu sáng chính"),
    "led_tube_18w": ElectricalDeviceSpec("led_tube_18w", "Đèn LED tuýp / bán nguyệt 18W", "lighting", 18.0, 0.90, False, "", 2.80, "Bếp / Gara / Hành lang"),
    "decorative_light_40w": ElectricalDeviceSpec("decorative_light_40w", "Đèn chùm / Đèn thả trang trí 40W", "lighting", 40.0, 0.90, False, "", 2.60, "Phòng khách / Bàn ăn"),
    "ip65_light_12w": ElectricalDeviceSpec("ip65_light_12w", "Đèn chống ẩm IP65 12W", "lighting", 12.0, 0.90, True, "", 2.50, "WC / Ban công / Sân thượng"),
    # Nhóm Ổ cắm & Gia dụng phổ thông
    "socket_double": ElectricalDeviceSpec("socket_double", "Ổ cắm đôi 2P+E (16A)", "socket", 300.0, 0.85, False, "doi_thuong", 0.40, "Ổ cắm tường thông dụng"),
    "socket_wet_ip44": ElectricalDeviceSpec("socket_wet_ip44", "Ổ cắm chống ẩm IP44 (RCBO)", "socket", 500.0, 0.85, True, "chong_am", 1.15, "Bếp / WC / Ban công"),
    "ceiling_fan": ElectricalDeviceSpec("ceiling_fan", "Quạt trần / Quạt treo tường (75W)", "appliance", 75.0, 0.85, False, "doi_thuong", 2.70, "Đấu dây riêng từ công tắc"),
    "exhaust_fan": ElectricalDeviceSpec("exhaust_fan", "Quạt hút mùi WC (35W)", "appliance", 35.0, 0.85, True, "chong_am", 2.40, "Chống ẩm khu WC"),
    "tv_media": ElectricalDeviceSpec("tv_media", "Cụm TV / Mạng LAN / Wi-Fi (200W)", "appliance", 200.0, 0.90, False, "doi_thuong", 1.10, "Phòng khách / Phòng ngủ"),
    "fridge": ElectricalDeviceSpec("fridge", "Tủ lạnh Inverter (350W)", "appliance", 350.0, 0.85, True, "chong_am", 0.60, "Bếp — nên tách lộ ổn định"),
    "range_hood": ElectricalDeviceSpec("range_hood", "Máy hút mùi bếp (250W)", "appliance", 250.0, 0.85, True, "chong_am", 2.10, "Trên bếp nấu"),
    "microwave_oven": ElectricalDeviceSpec("microwave_oven", "Lò vi sóng / Lò nướng (1.8kW)", "appliance", 1800.0, 0.95, True, "chong_am", 1.15, "Khu tủ bếp (RCBO 30mA)"),
    "dishwasher": ElectricalDeviceSpec("dishwasher", "Máy rửa bát (1.8kW)", "appliance", 1800.0, 0.92, True, "chong_am", 0.60, "Dưới bàn bếp (RCBO 30mA)"),
    # Nhóm Thiết bị công suất lớn (tách lộ riêng)
    "ac_9000": ElectricalDeviceSpec("ac_9000", "Điều hòa 9.000 BTU (0.9kW)", "dedicated", 900.0, 0.85, False, "ac_20A", 2.20, "Phòng ≤ 15 m²"),
    "ac_12000": ElectricalDeviceSpec("ac_12000", "Điều hòa 12.000 BTU (1.2kW)", "dedicated", 1200.0, 0.85, False, "ac_20A", 2.20, "Phòng 15–20 m²"),
    "ac_18000": ElectricalDeviceSpec("ac_18000", "Điều hòa 18.000 BTU (1.8kW)", "dedicated", 1800.0, 0.85, False, "ac_20A", 2.20, "Phòng 20–30 m²"),
    "ac_24000": ElectricalDeviceSpec("ac_24000", "Điều hòa 24.000 BTU (2.4kW)", "dedicated", 2400.0, 0.85, False, "ac_20A", 2.20, "Phòng khách lớn > 30 m²"),
    "induction_cooker": ElectricalDeviceSpec("induction_cooker", "Bếp từ đôi (4.0kW — RCBO 25A)", "dedicated", 4000.0, 0.95, True, "bep_tu", 0.80, "Cáp tối thiểu 4.0 mm²"),
    "water_heater": ElectricalDeviceSpec("water_heater", "Bình nóng lạnh (2.5kW — RCBO 16A)", "dedicated", 2500.0, 0.98, True, "binh_nong_lanh", 2.10, "Công tắc 2P 20A ngoài WC"),
    "washing_machine": ElectricalDeviceSpec("washing_machine", "Máy giặt / Sấy (2.0kW — RCBO 16A)", "dedicated", 2000.0, 0.85, True, "may_giat", 1.10, "Ổ cắm IP44 + cấp/thoát nước"),
    "ev_charger_7kw": ElectricalDeviceSpec("ev_charger_7kw", "Bộ sạc xe điện EV (7.0kW — RCBO 40A)", "dedicated", 7000.0, 0.98, True, "ev_charger", 1.20, "Gara — cáp 6.0 mm² riêng"),
}

MEP_PLUMBING_FIXTURE_LABELS: Dict[str, str] = {
    "wc": "Bồn cầu (WC)",
    "lavabo": "Lavabo rửa mặt",
    "shower": "Sen tắm nóng/lạnh",
    "kitchen_sink": "Chậu rửa bếp (+Bẫy mỡ)",
    "washing_machine": "Điểm cấp/thoát Máy giặt",
    "floor_drain": "Phễu thu sàn (FD)",
    "bibcock": "Vòi rửa sàn / sân",
}


def default_electrical_devices_for_room(room: Any) -> Dict[str, int]:
    """Sinh danh mục thiết bị điện thực tế mặc định cho 1 phòng theo công năng & diện tích."""
    rt = str(getattr(room, "room_type", "bedroom") or "bedroom")
    area = float(getattr(room, "area_m2", 12.0) or 12.0)
    devs: Dict[str, int] = {}

    if rt == "living":
        devs["socket_double"] = 3 if area >= 18.0 else 2
        devs["tv_media"] = 1
        devs["ceiling_fan"] = 1
        devs["decorative_light_40w"] = 1
    elif rt == "kitchen":
        devs["socket_wet_ip44"] = 3
        devs["fridge"] = 1
        devs["range_hood"] = 1
        devs["microwave_oven"] = 1
    elif rt == "bedroom":
        devs["socket_double"] = 3 if area >= 15.0 else 2
        devs["tv_media"] = 1
        devs["ceiling_fan"] = 1
    elif rt == "study":
        devs["socket_double"] = 2
        devs["tv_media"] = 1
        devs["ceiling_fan"] = 1
    elif rt == "wc":
        devs["socket_wet_ip44"] = 1
        devs["exhaust_fan"] = 1
    elif rt in ("balcony", "rooftop"):
        devs["socket_wet_ip44"] = 1
    elif rt == "basement_garage":
        devs["socket_wet_ip44"] = 2

    if bool(getattr(room, "has_ac", False)):
        btu = int(getattr(room, "ac_btu", 12000) or 12000)
        if btu <= 9500:
            devs["ac_9000"] = 1
        elif btu <= 13000:
            devs["ac_12000"] = 1
        elif btu <= 19000:
            devs["ac_18000"] = 1
        else:
            devs["ac_24000"] = 1
    if bool(getattr(room, "has_induction_cooker", False)):
        devs["induction_cooker"] = 1
    if bool(getattr(room, "has_water_heater", False)):
        devs["water_heater"] = 1
    if bool(getattr(room, "has_washing_machine", False)):
        devs["washing_machine"] = 1
    return devs


def sync_room_flags_from_electrical_devices(room: Any) -> None:
    """Đồng bộ ngược các cờ động lực (has_ac/ac_btu, bếp từ, nóng lạnh, máy giặt) từ bảng thiết bị điện."""
    devs = getattr(room, "electrical_devices", None) or {}
    if not isinstance(devs, dict) or not devs:
        return
    ac_btu_total = 0
    for k_ac, btu_v in (("ac_9000", 9000), ("ac_12000", 12000), ("ac_18000", 18000), ("ac_24000", 24000)):
        qty = max(0, int(devs.get(k_ac, 0) or 0))
        if qty > 0:
            ac_btu_total = max(ac_btu_total, btu_v)
    room.has_ac = ac_btu_total > 0
    room.ac_btu = ac_btu_total
    room.has_induction_cooker = int(devs.get("induction_cooker", 0) or 0) > 0
    room.has_water_heater = int(devs.get("water_heater", 0) or 0) > 0
    room.has_washing_machine = int(devs.get("washing_machine", 0) or 0) > 0
    if room.has_washing_machine:
        room.fixtures = dict(room.fixtures or {})
        room.fixtures["washing_machine"] = max(1, int(room.fixtures.get("washing_machine", 1) or 1))


def calc_room_extra_socket_loads(room: Any) -> Dict[str, Any]:
    """Tính tổng số ổ cắm & công suất phụ tải từ `room.electrical_devices` cho bộ giải Điện."""
    devs = getattr(room, "electrical_devices", None) or {}
    if not isinstance(devs, dict) or not devs:
        return {"has_custom": False, "dry_count": 0, "dry_kw": 0.0, "wet_count": 0, "wet_kw": 0.0, "ev_count": 0}

    dry_cnt, dry_w = 0, 0.0
    wet_cnt, wet_w = 0, 0.0
    ev_cnt = max(0, int(devs.get("ev_charger_7kw", 0) or 0))
    for k, qty_raw in devs.items():
        qty = max(0, int(qty_raw or 0))
        if qty <= 0 or k not in MEP_ELECTRICAL_CATALOG:
            continue
        spec = MEP_ELECTRICAL_CATALOG[k]
        if spec.group not in ("socket", "appliance"):
            continue
        if spec.is_wet_rcbo or bool(getattr(room, "is_wet_zone", False)):
            wet_cnt += qty
            wet_w += qty * spec.power_w
        else:
            dry_cnt += qty
            dry_w += qty * spec.power_w
    return {
        "has_custom": True,
        "dry_count": dry_cnt,
        "dry_kw": round(dry_w / 1000.0, 3),
        "wet_count": wet_cnt,
        "wet_kw": round(wet_w / 1000.0, 3),
        "ev_count": ev_cnt,
    }
