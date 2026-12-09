"""Danh mục Thiết bị Điện chuẩn Nhà phố Việt Nam (thuần Python, 0 import streamlit).

Hỗ trợ thêm/bớt thiết bị tùy chỉnh do kỹ sư khai báo và tự động lưu làm mặc định hệ thống
tại `config/mep_custom_devices.json`.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

_CUSTOM_CATALOG_PATH = Path(__file__).resolve().parents[2] / "config" / "mep_custom_devices.json"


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


_BUILTIN_ELECTRICAL_CATALOG: Dict[str, ElectricalDeviceSpec] = {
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

MEP_ELECTRICAL_CATALOG: Dict[str, ElectricalDeviceSpec] = dict(_BUILTIN_ELECTRICAL_CATALOG)

MEP_PLUMBING_FIXTURE_LABELS: Dict[str, str] = {
    "wc": "Bồn cầu (WC)",
    "lavabo": "Lavabo rửa mặt",
    "shower": "Sen tắm nóng/lạnh",
    "kitchen_sink": "Chậu rửa bếp (+Bẫy mỡ)",
    "washing_machine": "Điểm cấp/thoát Máy giặt",
    "floor_drain": "Phễu thu sàn (FD)",
    "bibcock": "Vòi rửa sàn / sân",
}

DEVICE_GROUP_LABELS: Dict[str, str] = {
    "lighting": "Chiếu sáng",
    "socket": "Ổ cắm",
    "appliance": "Thiết bị gia dụng (dùng chung lộ ổ cắm)",
    "dedicated": "Thiết bị công suất lớn (tách lộ CB riêng)",
}


def _slugify_device_key(label: str) -> str:
    norm = unicodedata.normalize("NFKD", str(label or "")).encode("ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "_", norm).strip("_")[:28] or "device"
    return f"custom_{slug}"


def _read_custom_devices_file(path: Path = _CUSTOM_CATALOG_PATH) -> Dict[str, ElectricalDeviceSpec]:
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    out: Dict[str, ElectricalDeviceSpec] = {}
    items = raw if isinstance(raw, list) else (raw.get("devices") if isinstance(raw, dict) else [])
    for it in items or []:
        if not isinstance(it, dict):
            continue
        k = str(it.get("key") or "").strip()
        lbl = str(it.get("label") or "").strip()
        if not k or not lbl or k in _BUILTIN_ELECTRICAL_CATALOG:
            continue
        grp = str(it.get("group") or "appliance")
        if grp not in DEVICE_GROUP_LABELS:
            grp = "appliance"
        out[k] = ElectricalDeviceSpec(
            key=k,
            label=lbl,
            group=grp,
            power_w=max(5.0, float(it.get("power_w", 300.0) or 300.0)),
            cos_phi=max(0.6, min(1.0, float(it.get("cos_phi", 0.90) or 0.90))),
            is_wet_rcbo=bool(it.get("is_wet_rcbo", False)),
            socket_type=str(it.get("socket_type") or ("chong_am" if it.get("is_wet_rcbo") else "doi_thuong")),
            mount_h_m=max(0.2, min(3.0, float(it.get("mount_h_m", 0.40) or 0.40))),
            note=str(it.get("note") or "Thiết bị người dùng thêm (mặc định hệ thống)"),
        )
    return out


def _write_custom_devices_file(custom_map: Dict[str, ElectricalDeviceSpec], path: Path = _CUSTOM_CATALOG_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"devices": [asdict(sp) for sp in custom_map.values()]}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def reload_electrical_catalog(path: Path = _CUSTOM_CATALOG_PATH) -> Dict[str, ElectricalDeviceSpec]:
    """Nạp lại danh mục gốc + toàn bộ thiết bị tùy chỉnh đã lưu mặc định của hệ thống."""
    MEP_ELECTRICAL_CATALOG.clear()
    MEP_ELECTRICAL_CATALOG.update(_BUILTIN_ELECTRICAL_CATALOG)
    MEP_ELECTRICAL_CATALOG.update(_read_custom_devices_file(path))
    return MEP_ELECTRICAL_CATALOG


def list_custom_device_keys() -> List[str]:
    return [k for k in MEP_ELECTRICAL_CATALOG.keys() if k not in _BUILTIN_ELECTRICAL_CATALOG]


def add_custom_electrical_device(
    label: str,
    group: str = "appliance",
    power_w: float = 500.0,
    is_wet_rcbo: bool = False,
    mount_h_m: float = 0.40,
    note: str = "",
    key: Optional[str] = None,
    path: Path = _CUSTOM_CATALOG_PATH,
) -> ElectricalDeviceSpec:
    """Thêm thiết bị mới vào Catalog và tự động lưu làm mặc định hệ thống."""
    clean_lbl = str(label or "").strip()
    if not clean_lbl:
        raise ValueError("Tên thiết bị không được để trống.")
    grp = group if group in DEVICE_GROUP_LABELS else "appliance"
    base_key = str(key or _slugify_device_key(clean_lbl)).strip()
    if not base_key.startswith("custom_") or base_key in _BUILTIN_ELECTRICAL_CATALOG:
        base_key = f"custom_{base_key}"
    final_key = base_key
    idx = 2
    while final_key in MEP_ELECTRICAL_CATALOG and key is None:
        final_key = f"{base_key}_{idx}"
        idx += 1

    sock_type = "" if grp == "lighting" else ("chong_am" if is_wet_rcbo else "doi_thuong")
    spec = ElectricalDeviceSpec(
        key=final_key,
        label=clean_lbl,
        group=grp,
        power_w=max(5.0, round(float(power_w or 300.0), 1)),
        cos_phi=0.90,
        is_wet_rcbo=bool(is_wet_rcbo),
        socket_type=sock_type,
        mount_h_m=max(0.20, min(3.00, round(float(mount_h_m or 0.40), 2))),
        note=str(note or "").strip() or "Thiết bị tùy chỉnh (mặc định hệ thống)",
    )
    custom_map = _read_custom_devices_file(path)
    custom_map[final_key] = spec
    _write_custom_devices_file(custom_map, path)
    MEP_ELECTRICAL_CATALOG[final_key] = spec
    return spec


def remove_custom_electrical_device(key: str, path: Path = _CUSTOM_CATALOG_PATH) -> bool:
    """Xóa 1 thiết bị tùy chỉnh khỏi Catalog mặc định hệ thống (không xóa danh mục lõi chuẩn)."""
    k = str(key or "").strip()
    if not k or k in _BUILTIN_ELECTRICAL_CATALOG:
        return False
    custom_map = _read_custom_devices_file(path)
    removed = k in custom_map or k in MEP_ELECTRICAL_CATALOG
    custom_map.pop(k, None)
    MEP_ELECTRICAL_CATALOG.pop(k, None)
    _write_custom_devices_file(custom_map, path)
    return removed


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


def collect_room_custom_dedicated_loads(room: Any) -> List[Dict[str, Any]]:
    """Trả về danh sách thiết bị tùy chỉnh thuộc nhóm tách lộ riêng (dedicated) đang bật trong phòng."""
    devs = getattr(room, "electrical_devices", None) or {}
    if not isinstance(devs, dict):
        return []
    out: List[Dict[str, Any]] = []
    for k, qty_raw in devs.items():
        if k in _BUILTIN_ELECTRICAL_CATALOG:
            continue
        qty = max(0, int(qty_raw or 0))
        sp = MEP_ELECTRICAL_CATALOG.get(k)
        if qty <= 0 or sp is None or sp.group != "dedicated":
            continue
        p_kw = round((sp.power_w * qty) / 1000.0, 2)
        min_mm2 = 6.0 if p_kw >= 5.0 else (4.0 if p_kw >= 3.2 else 2.5)
        out.append(
            {
                "key": k,
                "label": sp.label,
                "qty": qty,
                "p_kw": p_kw,
                "cos_phi": sp.cos_phi,
                "rcbo": bool(sp.is_wet_rcbo or getattr(room, "is_wet_zone", False)),
                "min_mm2": min_mm2,
                "mount_h_m": sp.mount_h_m,
            }
        )
    return out


# Tự động nạp thiết bị tùy chỉnh mặc định của hệ thống ngay khi import
reload_electrical_catalog()
