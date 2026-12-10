"""Danh mục Công năng Phòng dùng chung (SSOT) giữa Kết cấu (Bước 1–2) và Thiết kế MEP.

Thuần Python (0 import streamlit). Khớp 100% mã hoạt tải `LIVE_LOAD_PRESETS` (TCVN 2737:2023)
và tiêu chuẩn độ rọi / khu ẩm ướt MEP (TCVN 7114-1, QCVN 12:2014, TCVN 4513/4474).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from config.load_standards import LIVE_LOAD_PRESETS


@dataclass(frozen=True)
class RoomFunctionSpec:
    """Thông số chuẩn hóa 1–1 giữa TCVN 2737:2023 (Hoạt tải) và TCVN 7114 / QCVN 12 (MEP)."""

    key: str
    label: str
    live_load_kN_m2: float
    finish_extra_kN_m2: float
    usage_code: str
    mep_room_type: str
    target_lux: int
    is_wet_zone: bool = False
    default_ac: bool = False
    default_water_heater: bool = False
    default_induction_cooker: bool = False
    default_washing_machine: bool = False
    default_fixtures: Tuple[Tuple[str, int], ...] = field(default_factory=tuple)
    tcvn_note: str = ""

    def fixtures_dict(self) -> Dict[str, int]:
        return {k: int(v) for k, v in self.default_fixtures}


ROOM_FUNCTION_CATALOG: Dict[str, RoomFunctionSpec] = {
    "phong_khach": RoomFunctionSpec(
        key="phong_khach",
        label="Phòng khách",
        live_load_kN_m2=1.5,
        finish_extra_kN_m2=0.0,
        usage_code="A1_PHONG_O",
        mep_room_type="living",
        target_lux=200,
        is_wet_zone=False,
        default_ac=True,
        tcvn_note="TCVN 2737:2023 Bảng 4 (A1: 1.5 kN/m²) • TCVN 7114-1 (200 lx)",
    ),
    "bep_an": RoomFunctionSpec(
        key="bep_an",
        label="Phòng Bếp & Ăn",
        live_load_kN_m2=2.0,
        finish_extra_kN_m2=0.2,
        usage_code="A1_PHONG_O",
        mep_room_type="kitchen",
        target_lux=300,
        is_wet_zone=True,
        default_induction_cooker=True,
        default_fixtures=(("kitchen_sink", 1), ("floor_drain", 1)),
        tcvn_note="TCVN 2737:2023 (2.0 kN/m² thiên an toàn khu bếp) • QCVN 12 RCBO 30mA • Bẫy mỡ",
    ),
    "phong_ngu": RoomFunctionSpec(
        key="phong_ngu",
        label="Phòng ngủ",
        live_load_kN_m2=1.5,
        finish_extra_kN_m2=0.0,
        usage_code="A1_PHONG_O",
        mep_room_type="bedroom",
        target_lux=150,
        is_wet_zone=False,
        default_ac=True,
        tcvn_note="TCVN 2737:2023 Bảng 4 (A1: 1.5 kN/m²) • TCVN 7114-1 (150 lx)",
    ),
    "wc": RoomFunctionSpec(
        key="wc",
        label="WC / Nhà tắm",
        live_load_kN_m2=2.0,
        finish_extra_kN_m2=0.6,
        usage_code="A1_PHONG_O",
        mep_room_type="wc",
        target_lux=150,
        is_wet_zone=True,
        default_water_heater=True,
        default_fixtures=(("wc", 1), ("lavabo", 1), ("shower", 1), ("floor_drain", 1)),
        tcvn_note="TCVN 2737:2023 (2.0 kN/m² + vữa dốc/chống thấm) • RCBO 30mA + đẳng thế PE",
    ),
    "cau_thang": RoomFunctionSpec(
        key="cau_thang",
        label="Cầu thang & Sảnh",
        live_load_kN_m2=3.0,
        finish_extra_kN_m2=0.0,
        usage_code="A1_CAU_THANG",
        mep_room_type="stair_hall",
        target_lux=100,
        is_wet_zone=False,
        tcvn_note="TCVN 2737:2023 (Cầu thang/Hành lang: 3.0 kN/m²) • Công tắc đảo chiều",
    ),
    "cau_thang_wc": RoomFunctionSpec(
        key="cau_thang_wc",
        label="Cầu thang + WC (ô ghép)",
        live_load_kN_m2=3.0,
        finish_extra_kN_m2=0.35,
        usage_code="A1_CAU_THANG",
        mep_room_type="stair_wc_split",
        target_lux=150,
        is_wet_zone=True,
        default_water_heater=True,
        default_fixtures=(("wc", 1), ("lavabo", 1), ("shower", 1), ("floor_drain", 1)),
        tcvn_note="Ô ghép Kết cấu (3.0 kN/m² bất lợi) • MEP tự tách thành Sảnh thang + WC",
    ),
    "phong_tho_lam_viec": RoomFunctionSpec(
        key="phong_tho_lam_viec",
        label="Phòng thờ / Làm việc",
        live_load_kN_m2=2.0,
        finish_extra_kN_m2=0.0,
        usage_code="A1_PHONG_O",
        mep_room_type="study",
        target_lux=300,
        is_wet_zone=False,
        default_ac=True,
        tcvn_note="TCVN 2737:2023 (2.0 kN/m²) • TCVN 7114-1 (300 lx làm việc/đọc sách)",
    ),
    "ban_cong": RoomFunctionSpec(
        key="ban_cong",
        label="Ban công / Lô gia",
        live_load_kN_m2=2.0,
        finish_extra_kN_m2=0.4,
        usage_code="A1_BAN_CONG",
        mep_room_type="balcony",
        target_lux=100,
        is_wet_zone=True,
        default_fixtures=(("floor_drain", 1),),
        tcvn_note="TCVN 2737:2023 Bảng 4 (A1-BC: 2.0 kN/m²) • Ổ cắm/Đèn chống ẩm",
    ),
    "san_thuong": RoomFunctionSpec(
        key="san_thuong",
        label="Sân thượng / Mái sử dụng",
        live_load_kN_m2=2.0,
        finish_extra_kN_m2=0.5,
        usage_code="I1_SAN_THUONG",
        mep_room_type="rooftop",
        target_lux=75,
        is_wet_zone=True,
        default_fixtures=(("floor_drain", 2), ("bibcock", 1)),
        tcvn_note="TCVN 2737:2023 (I1: 2.0 kN/m²) • Thoát nước mưa + Chống thấm",
    ),
    "gara_ham": RoomFunctionSpec(
        key="gara_ham",
        label="Gara / Tầng hầm",
        live_load_kN_m2=3.5,
        finish_extra_kN_m2=0.3,
        usage_code="F_GARA_XE_CON",
        mep_room_type="basement_garage",
        target_lux=100,
        is_wet_zone=True,
        default_fixtures=(("floor_drain", 2), ("bibcock", 1)),
        tcvn_note="TCVN 2737:2023 (F: 3.5 kN/m²) • Đèn/Ổ cắm IP65 + RCBO",
    ),
    "giat_phoi": RoomFunctionSpec(
        key="giat_phoi",
        label="Khu giặt phơi",
        live_load_kN_m2=2.0,
        finish_extra_kN_m2=0.4,
        usage_code="I1_SAN_THUONG",
        mep_room_type="wc",
        target_lux=150,
        is_wet_zone=True,
        default_washing_machine=True,
        default_fixtures=(("washing_machine", 1), ("floor_drain", 1), ("bibcock", 1)),
        tcvn_note="TCVN 2737:2023 (2.0 kN/m²) • Lộ riêng Máy giặt qua RCBO 30mA",
    ),
    "thong_tang": RoomFunctionSpec(
        key="thong_tang",
        label="Ô trống / Giếng trời",
        live_load_kN_m2=0.0,
        finish_extra_kN_m2=0.0,
        usage_code="I2_MAI_KHONG_SD",
        mep_room_type="void",
        target_lux=0,
        is_wet_zone=False,
        tcvn_note="Ô thông tầng / không đổ sàn — không tính tải sàn & không bố trí đèn sàn",
    ),
}

ROOM_FUNCTION_KEYS: List[str] = list(ROOM_FUNCTION_CATALOG.keys())
ROOM_FUNCTION_LABELS: List[str] = [spec.label for spec in ROOM_FUNCTION_CATALOG.values()]
_LABEL_TO_KEY: Dict[str, str] = {spec.label.strip().lower(): spec.key for spec in ROOM_FUNCTION_CATALOG.values()}


def resolve_room_function_key(key_or_label: Optional[str], default: str = "phong_ngu") -> str:
    raw = str(key_or_label or "").strip()
    if raw in ROOM_FUNCTION_CATALOG:
        return raw
    low = raw.lower()
    if low in _LABEL_TO_KEY:
        return _LABEL_TO_KEY[low]
    if "khách" in low:
        return "phong_khach"
    if "bếp" in low or "ăn" in low:
        return "bep_an"
    if "thang" in low and "wc" in low:
        return "cau_thang"
    if "thang" in low or "sảnh" in low:
        return "cau_thang"
    if "wc" in low or "vệ sinh" in low or "tắm" in low:
        return "wc"
    if "giặt" in low:
        return "giat_phoi"
    if "thờ" in low or "làm việc" in low or "văn phòng" in low:
        return "phong_tho_lam_viec"
    if "ban công" in low or "lô gia" in low:
        return "ban_cong"
    if "sân thượng" in low or "mái" in low:
        return "san_thuong"
    if "gara" in low or "hầm" in low:
        return "gara_ham"
    if "trống" in low or "giếng trời" in low:
        return "thong_tang"
    return default if default in ROOM_FUNCTION_CATALOG else "phong_ngu"


def get_room_function_spec(key_or_label: Optional[str], default: str = "phong_ngu") -> RoomFunctionSpec:
    return ROOM_FUNCTION_CATALOG[resolve_room_function_key(key_or_label, default=default)]


def get_room_function_label(key_or_label: Optional[str], default: str = "phong_ngu") -> str:
    return get_room_function_spec(key_or_label, default=default).label


def infer_default_bay_function(
    story_index: int,
    num_stories: int,
    ix: int,
    iy: int,
    n_x: int,
    n_y: int,
    bay_mode: str = "Sàn chính",
    is_roof: bool = False,
    stair_bay: Optional[Tuple[int, int]] = None,
) -> str:
    mode_l = str(bay_mode or "").strip().lower()
    if mode_l == "trống":
        return "thong_tang"
    if mode_l == "cầu thang":
        return "cau_thang" if n_x == 1 else "cau_thang"
    if stair_bay is not None and (ix, iy) == stair_bay and not is_roof:
        return "cau_thang" if n_x == 1 else "cau_thang"

    if is_roof or mode_l == "sân thượng":
        if iy == 0:
            return "san_thuong"
        if stair_bay is not None and (ix, iy) == stair_bay:
            return "cau_thang"
        if iy == n_y - 1:
            return "giat_phoi"
        return "san_thuong"

    if story_index == -1:
        if iy == 0:
            return "phong_khach"
        if iy == n_y - 1:
            return "bep_an"
        if stair_bay is not None and (ix, iy) == stair_bay:
            return "cau_thang" if n_x == 1 else "cau_thang"
        return "cau_thang" if (iy == n_y // 2 and n_y >= 3) else "phong_khach"

    if story_index == num_stories - 1 and num_stories >= 3:
        if iy == 0:
            return "san_thuong"
        if iy == n_y - 1:
            return "phong_tho_lam_viec"
        return "cau_thang" if n_x == 1 else "giat_phoi"

    if iy == 0 or iy == n_y - 1:
        return "phong_ngu"
    if n_x >= 2 and ix == n_x - 1 and iy == n_y // 2:
        return "wc"
    return "cau_thang" if (n_y >= 3 and iy == n_y // 2) else "phong_ngu"


def get_slab_load_live_value(cfg: Any) -> float:
    ov = getattr(cfg, "qk_override_kN_m2", None)
    if ov is not None and float(ov) >= 0.0:
        return float(ov)
    ucode = str(getattr(cfg, "usage_code", "") or "")
    if ucode in LIVE_LOAD_PRESETS:
        return float(LIVE_LOAD_PRESETS[ucode].qk_kN_m2)
    return 1.5


def sync_bay_function_to_load_config(
    story: Any,
    bay_key: str,
    func_key_or_label: str,
    overwrite_custom: bool = True,
) -> RoomFunctionSpec:
    """Ghi công năng vào `story.bay_functions` và tự động đồng bộ hoạt tải + tĩnh tải phụ vào `story.bay_loads`."""
    from models.project_submodels import SlabLoadConfig

    spec = get_room_function_spec(func_key_or_label)
    if not isinstance(getattr(story, "bay_functions", None), dict):
        story.bay_functions = {}
    story.bay_functions[str(bay_key)] = spec.key

    if not isinstance(getattr(story, "bay_loads", None), dict):
        story.bay_loads = {}

    cur_cfg = story.bay_loads.get(str(bay_key))
    if not isinstance(cur_cfg, SlabLoadConfig):
        cur_cfg = SlabLoadConfig()
        story.bay_loads[str(bay_key)] = cur_cfg

    if overwrite_custom:
        cur_cfg.usage_code = spec.usage_code
        preset_qk = float(LIVE_LOAD_PRESETS[spec.usage_code].qk_kN_m2) if spec.usage_code in LIVE_LOAD_PRESETS else 1.5
        if abs(float(spec.live_load_kN_m2) - preset_qk) > 1e-6:
            cur_cfg.qk_override_kN_m2 = float(spec.live_load_kN_m2)
        else:
            cur_cfg.qk_override_kN_m2 = -1.0
        cur_cfg.extra_dead_kN_m2 = float(spec.finish_extra_kN_m2)
    return spec


def ensure_story_bay_functions(info: Any) -> None:
    """Điền mặc định công năng cho các ô sàn chưa có khóa (không ghi đè lựa chọn đã lưu)."""
    grid = getattr(info, "grid", None)
    stories = list(getattr(info, "stories", None) or [])
    if grid is None or not stories:
        return
    n_x = len(grid.x_spans_m)
    n_y = len(grid.y_spans_m)
    n_st = len(stories)
    sw = getattr(info, "stairwell", None)
    stair_bay = (
        (int(getattr(sw, "bay_ix", 0)), int(getattr(sw, "bay_iy", 1)))
        if (sw is not None and bool(getattr(sw, "enabled", False)))
        else None
    )

    for s_idx, st_obj in enumerate(stories):
        if not isinstance(getattr(st_obj, "bay_functions", None), dict):
            st_obj.bay_functions = {}
        for ix in range(n_x):
            for iy in range(n_y):
                kb = f"{ix}-{iy}"
                if kb not in st_obj.bay_functions or st_obj.bay_functions[kb] not in ROOM_FUNCTION_CATALOG:
                    mode_b = info.get_bay_mode(st_obj, ix, iy) if hasattr(info, "get_bay_mode") else (st_obj.bay_modes or {}).get(kb, "Sàn chính")
                    st_obj.bay_functions[kb] = infer_default_bay_function(
                        story_index=s_idx,
                        num_stories=n_st,
                        ix=ix,
                        iy=iy,
                        n_x=n_x,
                        n_y=n_y,
                        bay_mode=mode_b,
                        is_roof=bool(getattr(st_obj, "is_roof", False)),
                        stair_bay=stair_bay,
                    )

# Danh sách nhãn công năng hiển thị cho người dùng chọn trên Tab Sàn (bỏ 'Cầu thang + WC (ô ghép)')
HIDDEN_UI_ROOM_FUNCTION_KEYS = frozenset({"cau_thang_wc"})
SLAB_UI_ROOM_FUNCTION_LABELS: List[str] = [
    spec.label for k, spec in ROOM_FUNCTION_CATALOG.items() if k not in HIDDEN_UI_ROOM_FUNCTION_KEYS
]
