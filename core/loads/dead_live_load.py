"""Tính tĩnh tải các lớp hoàn thiện sàn, tải tường (trên dầm & trên sàn), tải cầu thang và hoạt tải (TCVN 2737:2023)."""

import math
from dataclasses import dataclass
from typing import Any, Dict, List

from config.load_standards import LIVE_LOAD_PRESETS, MATERIAL_UNIT_WEIGHTS

EXTRA_WALL_MATERIALS: Dict[str, Dict[str, Any]] = {
    "tuong_gach_nhe_aac": {
        "label": "Gạch nhẹ AAC (8.5 kN/m³)",
        "gamma_kN_m3": 8.5,
        "gamma_f": 1.1,
        "default_plaster_mm": 15.0,
    },
    "vach_thach_cao_kinh": {
        "label": "Vách nhẹ thạch cao / kính (3.5 kN/m³)",
        "gamma_kN_m3": 3.5,
        "gamma_f": 1.1,
        "default_plaster_mm": 0.0,
    },
    "tuong_gach_block_bt": {
        "label": "Gạch Block bê tông (15 kN/m³)",
        "gamma_kN_m3": 15.0,
        "gamma_f": 1.1,
        "default_plaster_mm": 20.0,
    },
    "vach_thach_cao_khung_xuong": {
        "label": "Tường ngăn thạch cao khung xương (4.5 kN/m³)",
        "gamma_kN_m3": 4.5,
        "gamma_f": 1.1,
        "default_plaster_mm": 0.0,
    },
    "vach_tam_cemboard_panel": {
        "label": "Vách tấm Cemboard / Panel EPS nhẹ (6.5 kN/m³)",
        "gamma_kN_m3": 6.5,
        "gamma_f": 1.1,
        "default_plaster_mm": 0.0,
    },
    "vach_kinh_cuong_luc": {
        "label": "Vách kính cường lực + khung nhôm (3.5 kN/m³)",
        "gamma_kN_m3": 3.5,
        "gamma_f": 1.1,
        "default_plaster_mm": 0.0,
    },
}

WALL_MATERIAL_LABELS: Dict[str, str] = {
    "tuong_gach_ong_xay_vua": "Gạch ống rỗng (18 kN/m³)",
    "tuong_gach_dac": "Gạch đặc (20 kN/m³)",
    "tuong_gach_nhe_aac": "Gạch nhẹ AAC (8.5 kN/m³)",
    "tuong_gach_block_bt": "Gạch Block bê tông (15 kN/m³)",
    "vach_thach_cao_khung_xuong": "Tường ngăn thạch cao khung xương (4.5 kN/m³)",
    "vach_tam_cemboard_panel": "Vách tấm Cemboard / Panel EPS (6.5 kN/m³)",
    "vach_kinh_cuong_luc": "Vách kính cường lực + nhôm (3.5 kN/m³)",
    "vach_thach_cao_kinh": "Vách thạch cao / kính nhẹ (3.5 kN/m³)",
}

WALL_DRAW_PRESETS: List[Dict[str, Any]] = [
    {"key": "gach_ong_200", "label": "Tường 200 — Gạch ống (4.14 kN/m²)", "thickness_mm": 200, "brick_type": "tuong_gach_ong_xay_vua", "color": "#f97316", "default_opening": 0.0},
    {"key": "gach_ong_100", "label": "Tường 100 — Gạch ống (2.34 kN/m²)", "thickness_mm": 100, "brick_type": "tuong_gach_ong_xay_vua", "color": "#22d3ee", "default_opening": 0.15},
    {"key": "gach_dac_200", "label": "Tường 200 — Gạch đặc (4.54 kN/m²)", "thickness_mm": 200, "brick_type": "tuong_gach_dac", "color": "#ef4444", "default_opening": 0.0},
    {"key": "gach_dac_100", "label": "Tường 100 — Gạch đặc (2.54 kN/m²)", "thickness_mm": 100, "brick_type": "tuong_gach_dac", "color": "#fb7185", "default_opening": 0.15},
    {"key": "aac_200", "label": "Tường 200 — Gạch nhẹ AAC (1.97 kN/m²)", "thickness_mm": 200, "brick_type": "tuong_gach_nhe_aac", "color": "#10b981", "default_opening": 0.0},
    {"key": "aac_100", "label": "Tường 100 — Gạch nhẹ AAC (1.12 kN/m²)", "thickness_mm": 100, "brick_type": "tuong_gach_nhe_aac", "color": "#34d399", "default_opening": 0.15},
    {"key": "block_200", "label": "Tường 200 — Gạch Block BT (3.36 kN/m²)", "thickness_mm": 200, "brick_type": "tuong_gach_block_bt", "color": "#f59e0b", "default_opening": 0.0},
    {"key": "block_100", "label": "Tường 100 — Gạch Block BT (1.86 kN/m²)", "thickness_mm": 100, "brick_type": "tuong_gach_block_bt", "color": "#fbbf24", "default_opening": 0.15},
    {"key": "thach_cao_100", "label": "Tường ngăn thạch cao khung xương 100 (0.45 kN/m²)", "thickness_mm": 100, "brick_type": "vach_thach_cao_khung_xuong", "color": "#e879f9", "default_opening": 0.10},
    {"key": "cemboard_100", "label": "Vách tấm Cemboard / Panel EPS 100 (0.65 kN/m²)", "thickness_mm": 100, "brick_type": "vach_tam_cemboard_panel", "color": "#a78bfa", "default_opening": 0.10},
    {"key": "kinh_cuong_luc", "label": "Vách kính cường lực + khung nhôm (0.35 kN/m²)", "thickness_mm": 100, "brick_type": "vach_kinh_cuong_luc", "color": "#38bdf8", "default_opening": 0.0},
]


def get_wall_material_physics_map() -> Dict[str, Dict[str, float]]:
    """Xuất bảng thông số vật lý từng loại tường (gamma, gamma_f, plaster_mm) dùng chung cho Python & CAD JS."""
    out: Dict[str, Dict[str, float]] = {}
    for k in WALL_MATERIAL_LABELS.keys():
        if k in EXTRA_WALL_MATERIALS:
            em = EXTRA_WALL_MATERIALS[k]
            out[k] = {
                "gamma_kN_m3": float(em["gamma_kN_m3"]),
                "gamma_f": float(em["gamma_f"]),
                "plaster_mm": float(em["default_plaster_mm"]),
            }
        else:
            bm = MATERIAL_UNIT_WEIGHTS.get(k, MATERIAL_UNIT_WEIGHTS["tuong_gach_ong_xay_vua"])
            out[k] = {
                "gamma_kN_m3": float(bm["gamma_kN_m3"]),
                "gamma_f": float(bm["gamma_f"]),
                "plaster_mm": 30.0,
            }
    return out


@dataclass
class SlabLayer:
    name: str
    thickness_mm: float
    unit_weight_kN_m3: float
    gamma_f: float

    @property
    def gk_kN_m2(self) -> float:
        """Tải trọng tiêu chuẩn (kN/m2)."""
        return round((self.thickness_mm / 1000.0) * self.unit_weight_kN_m3, 3)

    @property
    def gd_kN_m2(self) -> float:
        """Tải trọng tính toán (kN/m2)."""
        return round(self.gk_kN_m2 * self.gamma_f, 3)


def get_default_finishing_layers() -> List[SlabLayer]:
    """Cấu tạo các lớp hoàn thiện sàn nhà phố điển hình (chưa gồm bản BTCT)."""
    return [
        SlabLayer("Gạch lát nền Ceramic", 10.0, 20.0, 1.1),
        SlabLayer("Vữa lót xi măng tạo phẳng", 30.0, 18.0, 1.3),
        SlabLayer("Vữa trát trần mặt dưới", 15.0, 18.0, 1.3),
        SlabLayer("Hệ trần thạch cao + M&E (quy đổi)", 10.0, 15.0, 1.2),
    ]


def get_default_finishing_presets() -> Dict[str, List[SlabLayer]]:
    """Thư viện 4 bộ lớp hoàn thiện sàn chuẩn dùng để gán riêng cho từng ô sàn & ban công."""
    return {
        "Phòng ở (Chuẩn)": get_default_finishing_layers(),
        "WC / Khu ướt (Chống thấm)": [
            SlabLayer("Gạch chống trượt WC", 10.0, 20.0, 1.1),
            SlabLayer("Vữa chống thấm & tạo dốc", 40.0, 18.0, 1.3),
            SlabLayer("Bê tông nhẹ / xà bần tôn nền WC", 60.0, 14.0, 1.3),
            SlabLayer("Vữa trát trần mặt dưới", 15.0, 18.0, 1.3),
            SlabLayer("Trần thạch cao chống ẩm + M&E", 10.0, 15.0, 1.2),
        ],
        "Ban công / Lô gia": [
            SlabLayer("Gạch lát ngoài trời", 10.0, 20.0, 1.1),
            SlabLayer("Vữa tạo dốc thoát nước", 40.0, 18.0, 1.3),
            SlabLayer("Vữa trát trần mặt dưới", 15.0, 18.0, 1.3),
        ],
        "Mái / Sân thượng chống nóng": [
            SlabLayer("Gạch chống nóng / lát sân thượng", 25.0, 18.0, 1.2),
            SlabLayer("Vữa chống thấm & tạo dốc mái", 50.0, 18.0, 1.3),
            SlabLayer("Lớp bê tông nhẹ / xốp cách nhiệt", 50.0, 12.0, 1.2),
            SlabLayer("Vữa trát trần mặt dưới", 15.0, 18.0, 1.3),
        ],
    }


def resolve_finishing_layers_for_preset(
    preset_name: str,
    custom_presets: Dict[str, List[Dict[str, Any]]] | None = None,
    fallback_layers: List[SlabLayer] | None = None,
) -> List[SlabLayer]:
    """Tra bộ lớp hoàn thiện tương ứng với tên preset (hỗ trợ preset mặc định & tùy chỉnh lưu trong ProjectInfo)."""
    if not preset_name or preset_name == "Mặc định":
        return fallback_layers if fallback_layers is not None else get_default_finishing_layers()

    if custom_presets and preset_name in custom_presets:
        raw_list = custom_presets[preset_name]
        layers: List[SlabLayer] = []
        for item in raw_list:
            if isinstance(item, SlabLayer):
                layers.append(item)
            elif isinstance(item, dict):
                layers.append(
                    SlabLayer(
                        name=str(item.get("name", "Lớp hoàn thiện")),
                        thickness_mm=float(item.get("thickness_mm", 0.0)),
                        unit_weight_kN_m3=float(item.get("unit_weight_kN_m3", 18.0)),
                        gamma_f=float(item.get("gamma_f", 1.2)),
                    )
                )
        if layers:
            return layers

    defaults = get_default_finishing_presets()
    if preset_name in defaults:
        return defaults[preset_name]
    return fallback_layers if fallback_layers is not None else get_default_finishing_layers()


def calc_slab_loads(
    thickness_mm: float,
    usage_code: str,
    finishing_layers: List[SlabLayer] | None = None,
    partition_load_kN_m2: float = 0.0,
    extra_dead_kN_m2: float = 0.0,
    qk_override_kN_m2: float | None = None,
) -> Dict[str, float]:
    """
    Tính tổng tĩnh tải và hoạt tải phân bố đều trên 1m² sàn.
    - partition_load_kN_m2: Tải tường ngăn xây trực tiếp lên sàn quy đổi (tiêu chuẩn, kN/m²).
    - extra_dead_kN_m2: Tĩnh tải bổ sung (tôn nền, bồn hoa...) (tiêu chuẩn, kN/m²).
    - qk_override_kN_m2: Nếu >= 0, ghi đè hoạt tải tiêu chuẩn thay vì tra theo usage_code.
    """
    layers = finishing_layers if finishing_layers is not None else get_default_finishing_layers()
    btct = MATERIAL_UNIT_WEIGHTS["be_tong_cot_thep"]

    # 1. Trọng lượng bản thân sàn BTCT
    self_gk = round((thickness_mm / 1000.0) * btct["gamma_kN_m3"], 3)
    self_gd = round(self_gk * btct["gamma_f"], 3)

    # 2. Các lớp hoàn thiện
    finish_gk = round(sum(layer.gk_kN_m2 for layer in layers), 3)
    finish_gd = round(sum(layer.gd_kN_m2 for layer in layers), 3)

    # 3. Tường ngăn quy đổi & tĩnh tải bổ sung (nếu có)
    part_gk = round(max(partition_load_kN_m2, 0.0), 3)
    part_gd = round(part_gk * 1.1, 3)

    extra_gk = round(max(extra_dead_kN_m2, 0.0), 3)
    extra_gd = round(extra_gk * 1.1, 3)

    total_gk = round(self_gk + finish_gk + part_gk + extra_gk, 3)
    total_gd = round(self_gd + finish_gd + part_gd + extra_gd, 3)

    # 4. Hoạt tải theo công năng (TCVN 2737:2023 Bảng 4) hoặc giá trị ghi đè thủ công
    preset = LIVE_LOAD_PRESETS.get(usage_code, LIVE_LOAD_PRESETS["A1_PHONG_O"])
    if qk_override_kN_m2 is not None and float(qk_override_kN_m2) >= 0.0:
        qk = round(float(qk_override_kN_m2), 3)
        gamma_q = 1.3  # Mục 8.3.5a TCVN 2737:2023
        qd = round(qk * gamma_q, 3)
    else:
        qk = preset.qk_kN_m2
        qd = round(qk * preset.gamma_f, 3)
    qk_long_term = round(qk * preset.long_term_ratio, 3)

    return {
        "self_gk": self_gk,
        "self_gd": self_gd,
        "finish_gk": finish_gk,
        "finish_gd": finish_gd,
        "partition_gk": part_gk,
        "partition_gd": part_gd,
        "extra_gk": extra_gk,
        "extra_gd": extra_gd,
        "total_gk": total_gk,
        "total_gd": total_gd,
        "qk": qk,
        "qd": qd,
        "qk_long_term": qk_long_term,
        "total_std_kN_m2": round(total_gk + qk, 3),
        "total_design_kN_m2": round(total_gd + qd, 3),
    }


def calc_wall_line_load(
    wall_height_m: float,
    wall_thickness_mm: int = 100,
    brick_type: str = "tuong_gach_ong_xay_vua",
    plaster_thickness_mm: float | None = None,
    opening_ratio: float = 0.0,
) -> Dict[str, float]:
    """
    Tính tải trọng tường xây phân bố đều (kN/m) — hỗ trợ gạch ống, gạch đặc, gạch nhẹ AAC & vách thạch cao/kính.
    - plaster_thickness_mm: Tổng chiều dày trát 2 mặt (None = tự chọn: 30mm gạch đất nung, 15mm AAC, 0mm vách nhẹ).
    - opening_ratio: Tỷ lệ diện tích lỗ cửa (0.0 đến 0.6).
    """
    if wall_height_m <= 0 or wall_thickness_mm <= 0:
        return {"gk_kN_m": 0.0, "gd_kN_m": 0.0}

    extra_mat = EXTRA_WALL_MATERIALS.get(brick_type)
    if extra_mat is not None:
        brick = extra_mat
        if float(extra_mat.get("default_plaster_mm", 0.0)) <= 0.0:
            eff_plaster_mm = 0.0
        else:
            eff_plaster_mm = extra_mat["default_plaster_mm"] if plaster_thickness_mm is None else float(plaster_thickness_mm)
    else:
        brick = MATERIAL_UNIT_WEIGHTS.get(brick_type, MATERIAL_UNIT_WEIGHTS["tuong_gach_ong_xay_vua"])
        eff_plaster_mm = 30.0 if plaster_thickness_mm is None else float(plaster_thickness_mm)

    mortar = MATERIAL_UNIT_WEIGHTS["vua_xi_mang"]
    reduce_factor = max(0.0, min(1.0, 1.0 - opening_ratio))

    brick_gk = (wall_thickness_mm / 1000.0) * brick["gamma_kN_m3"] * wall_height_m * reduce_factor
    plaster_gk = (eff_plaster_mm / 1000.0) * mortar["gamma_kN_m3"] * wall_height_m * reduce_factor

    brick_gd = brick_gk * brick["gamma_f"]
    plaster_gd = plaster_gk * mortar["gamma_f"]

    return {
        "gk_kN_m": round(brick_gk + plaster_gk, 3),
        "gd_kN_m": round(brick_gd + plaster_gd, 3),
    }


def calc_slab_partition_wall_equiv_load(
    partition_walls: List[Any],
    bay_area_m2: float,
) -> Dict[str, float]:
    """
    Quy đổi danh sách các đoạn tường ngăn đặt trực tiếp trên 1 ô sàn sang tải phân bố đều tương đương (kN/m²).
    Bảo toàn tổng trọng lượng: equiv_kN_m2 * bay_area_m2 == Σ(g_w * L_w).
    """
    if not partition_walls or bay_area_m2 <= 1e-6:
        return {
            "total_gk_kN": 0.0,
            "total_gd_kN": 0.0,
            "equiv_gk_kN_m2": 0.0,
            "equiv_gd_kN_m2": 0.0,
        }

    tot_gk = 0.0
    tot_gd = 0.0
    for pw in partition_walls:
        w_len = max(0.0, float(getattr(pw, "length_m", 0.0)))
        w_h = max(0.0, float(getattr(pw, "height_m", 0.0)))
        w_th = int(getattr(pw, "thickness_mm", 0))
        if w_len <= 0 or w_h <= 0 or w_th <= 0:
            continue
        wl = calc_wall_line_load(
            wall_height_m=w_h,
            wall_thickness_mm=w_th,
            brick_type=str(getattr(pw, "brick_type", "tuong_gach_ong_xay_vua")),
            opening_ratio=float(getattr(pw, "opening_ratio", 0.0)),
        )
        tot_gk += wl["gk_kN_m"] * w_len
        tot_gd += wl["gd_kN_m"] * w_len

    return {
        "total_gk_kN": round(tot_gk, 3),
        "total_gd_kN": round(tot_gd, 3),
        "equiv_gk_kN_m2": round(tot_gk / bay_area_m2, 3),
        "equiv_gd_kN_m2": round(tot_gd / bay_area_m2, 3),
    }


def calc_stairwell_plan_loads(
    story_height_m: float,
    stairwell: Any,
    finishing_layers: List[SlabLayer] | None = None,
    well_area_m2: float | None = None,
    well_span_dcn_m: float | None = None,
) -> Dict[str, Any]:
    """
    Tính chính xác tải trọng cầu thang quy về hình chiếu bằng (kN/m² ô thang & tổng kN)
    cho cả 5 dạng cầu thang khai báo ở Tab 1 (dùng chung cho Tab 1, Bước 2, Bước 3 & Bước 4):
    - 1_ve_thang: 1 vế thẳng, không chiếu nghỉ & không DCN.
    - 2_ve_chu_U: 2 vế song song + 1 chiếu nghỉ + 1 DCN.
    - 2_ve_chu_L: 2 vế vuông góc + 1 chiếu nghỉ góc + 1 DCN.
    - 3_ve_chu_U: 3 vế + 2 chiếu nghỉ + 2 DCN (tự trừ lỗ rỗng thang máy / giếng trời ở giữa).
    - ban_gap_khuc: bản ziczac BTCT toàn khối (không xây bậc gạch, hệ số gấp (h+b)/b).
    Lưu ý: Giá trị tính toán (_gd, qd) chưa nhân γ_n (γ_n được nhân tập trung ở load_transfer & tổ hợp FEM).
    """
    import math as _math
    from config.load_standards import LIVE_LOAD_PRESETS as _LIVE_PRESETS

    _ = finishing_layers  # Hoàn thiện thang dùng chuẩn đá granite + vữa + trát đáy bản thang
    type_names = {
        "2_ve_chu_U": "Thang 2 vế chữ U (có chiếu nghỉ)",
        "1_ve_thang": "Thang 1 vế thẳng (chữ I — không DCN)",
        "2_ve_chu_L": "Thang 2 vế chữ L (vuông góc 90°)",
        "3_ve_chu_U": "Thang 3 vế chữ U (2 chiếu nghỉ phẳng — ôm thang máy)",
        "3_ve_chu_U_2cn_chia_bac": "Thang 3 vế chữ U — 2 chiếu nghỉ đều chia bậc",
        "3_ve_chu_U_1cn_chia_bac": "Thang 3 vế chữ U — 1 chiếu nghỉ chia bậc",
        "ban_gap_khuc": "Thang bản gấp khúc (Ziczac — 2 lớp thép)",
        "thang_tron": "Thang tròn / Thang cong không trụ (bản cong xoắn)",
        "thang_xoan_oc": "Thang xoắn ốc có trụ giữa (bậc console ngàm trụ)",
    }

    stype = str(getattr(stairwell, "stair_type_code", "2_ve_chu_U") or "2_ve_chu_U")
    if stype not in type_names:
        stype = "2_ve_chu_U"
    stype_name = type_names[stype]

    H_m = max(2.2, float(story_height_m or 3.4))
    n_tot = max(10, int(getattr(stairwell, "num_steps", 21) or 21))
    tread_mm = max(200.0, float(getattr(stairwell, "tread_mm", 260.0) or 260.0))
    tread_m = tread_mm / 1000.0
    waist_mm = max(100, int(getattr(stairwell, "waist_mm", 130) or 130))
    fw = max(0.8, float(getattr(stairwell, "flight_width_m", 1.1) or 1.1))
    lw = max(0.9, float(getattr(stairwell, "landing_width_m", 1.1) or 1.1))
    dcn_h_m = max(0.20, float(getattr(stairwell, "landing_beam_h_mm", 300) or 300) / 1000.0)
    sd = str(getattr(stairwell, "span_direction", "Y") or "Y").upper()

    step_rise_mm = (H_m * 1000.0) / n_tot
    cos_a = tread_mm / _math.hypot(step_rise_mm, tread_mm)

    # Tĩnh tải đơn vị trên 1 m² hình chiếu bằng bản vế nghiêng (tách rõ BT bản thân & bậc/hoàn thiện)
    if stype == "ban_gap_khuc":
        fold_ratio = (step_rise_mm + tread_mm) / max(tread_mm, 150.0)
        self_fl_k = (waist_mm / 1000.0) * 25.0 * fold_ratio
        self_fl_d = self_fl_k * 1.1
        fin_fl_k = 1.1 + 0.015 * 18.0 * fold_ratio
        fin_fl_d = fin_fl_k * 1.25
    else:
        self_fl_k = ((waist_mm / 1000.0) * 25.0) / cos_a
        self_fl_d = self_fl_k * 1.1
        brick_step_k = 0.5 * (step_rise_mm / 1000.0) * 18.0
        surf_fin_k = 1.4 + (0.015 * 18.0) / cos_a
        fin_fl_k = brick_step_k + surf_fin_k
        fin_fl_d = brick_step_k * 1.1 + surf_fin_k * 1.25

    # Tĩnh tải đơn vị trên 1 m² bản chiếu nghỉ ngang
    self_la_k = (waist_mm / 1000.0) * 25.0
    self_la_d = self_la_k * 1.1
    fin_la_k = 1.2
    fin_la_d = fin_la_k * 1.25

    live = _LIVE_PRESETS["A1_CAU_THANG"]
    q_live_k = float(live.qk_kN_m2)
    q_live_d = q_live_k * float(live.gamma_f)

    # Diện tích chịu tải thực tế của các vế, chiếu nghỉ & số lượng DCN theo từng dạng thang
    well_span_dcn = float(well_span_dcn_m) if (well_span_dcn_m is not None and well_span_dcn_m > 0.4) else max(1.8, float(getattr(stairwell, "width_m", 2.4) or 2.4))
    has_well_area = well_area_m2 is not None and float(well_area_m2) > 0.2
    A_well_cap = float(well_area_m2) if has_well_area else 1e9

    if stype == "1_ve_thang":
        n_dcn = 0
        A_la = 0.0
        A_fl = min(A_well_cap, fw * max(1, n_tot - 1) * tread_m)
        transfer_desc = f"Truyền 1P (50%–50%) lên 2 dầm {'chính X' if sd == 'Y' else 'dọc Y'} (không có DCN)"
    elif stype == "2_ve_chu_L":
        n_dcn = 1
        f1 = max(4, min(n_tot - 4, int(getattr(stairwell, "flight1_steps", _math.ceil(n_tot * 0.55)) or _math.ceil(n_tot * 0.55))))
        f2 = max(3, n_tot - f1)
        l_cn = max(lw, fw)
        A_la = min(0.42 * A_well_cap, l_cn * l_cn) if has_well_area else (l_cn * l_cn)
        A_fl = min(max(0.0, A_well_cap - A_la), fw * (max(1, f1 - 1) + max(1, f2 - 1)) * tread_m)
        transfer_desc = "Truyền 2P về hệ dầm biên bao quanh ô thang + 1 DCN góc"
    elif stype in ("3_ve_chu_U", "3_ve_chu_U_2cn_chia_bac", "3_ve_chu_U_1cn_chia_bac"):
        n_dcn = 2
        winder_n = 4 if stype == "3_ve_chu_U_2cn_chia_bac" else (2 if stype == "3_ve_chu_U_1cn_chia_bac" else 0)
        mid = max(2, min(8, int(getattr(stairwell, "middle_flight_steps", 3) or 3)))
        rem = max(6, n_tot - mid - winder_n)
        f1 = _math.ceil(rem / 2)
        f3 = rem - f1
        raw_la_tot = min(0.38 * A_well_cap, 2.0 * fw * lw) if has_well_area else (2.0 * fw * lw)
        # Chiếu nghỉ chia bậc mang thêm tải xây bậc tương đương vế thang
        winder_la = raw_la_tot if stype == "3_ve_chu_U_2cn_chia_bac" else (0.5 * raw_la_tot if stype == "3_ve_chu_U_1cn_chia_bac" else 0.0)
        A_la = max(0.0, raw_la_tot - winder_la)
        A_fl = min(max(0.0, A_well_cap - A_la), fw * (max(1, f1 - 1) + max(1, mid - 1) + max(1, f3 - 1)) * tread_m + winder_la)
        if stype == "3_ve_chu_U_2cn_chia_bac":
            transfer_desc = "Thang 3 vế (2 chiếu nghỉ chia bậc): truyền 2P về hệ dầm bao quanh + 2 DCN"
        elif stype == "3_ve_chu_U_1cn_chia_bac":
            transfer_desc = "Thang 3 vế (1 chiếu nghỉ chia bậc + 1 CN phẳng): truyền 2P về hệ dầm bao quanh + 2 DCN"
        else:
            transfer_desc = "Truyền 2P về hệ dầm bao quanh + 2 DCN (đã trừ lỗ rỗng thang máy / giếng trời)"
    elif stype == "thang_tron":
        n_dcn = 0
        A_la = 0.0
        r_out = max(1.1, 0.5 * well_span_dcn)
        r_in = max(0.35, r_out - fw)
        annular_a = 0.75 * _math.pi * max(0.4, (r_out ** 2 - r_in ** 2))
        A_fl = min(A_well_cap, max(fw * max(1, n_tot - 1) * tread_m * 0.85, annular_a))
        transfer_desc = "Thang tròn/cong không trụ (không DCN): truyền phản lực + mô-men xoắn cục bộ vào DT & CT"
    elif stype == "thang_xoan_oc":
        n_dcn = 0
        A_la = 0.0
        r_out = max(0.95, 0.5 * well_span_dcn)
        disc_a = _math.pi * (r_out ** 2)
        A_fl = min(A_well_cap, max(1.8, disc_a * 0.92))
        transfer_desc = "Thang xoắn ốc trụ giữa (không DCN): ~80% tải đứng xuống chân trụ/CT, đỉnh neo vào DT"
    else:  # 2_ve_chu_U & ban_gap_khuc
        n_dcn = 1
        f1 = _math.ceil(n_tot / 2)
        A_la = min(0.45 * A_well_cap, well_span_dcn * lw) if has_well_area else (well_span_dcn * lw)
        A_fl = min(max(0.0, A_well_cap - A_la), 2.0 * fw * max(1, f1 - 1) * tread_m)
        transfer_desc = f"Truyền 1P (50%–50%) lên 2 dầm {'chính X' if sd == 'Y' else 'dọc Y'} + 1 DCN"

    user_has_dcn = bool(getattr(stairwell, "has_landing_beam", True))
    if not user_has_dcn and n_dcn > 0:
        n_dcn = 0
        transfer_desc = f"{transfer_desc} (không DCN — bản gãy khúc tự mang)"

    A_loaded = max(0.4, A_fl + A_la)
    # Khi không truyền well_area_m2 (lời gọi đơn vị cũ), quy chiếu trực tiếp trên A_loaded để giữ nguyên qk=3.0
    A_well = max(0.4, float(well_area_m2)) if has_well_area else A_loaded
    A_void = max(0.0, A_well - A_loaded)

    G_dcn_k = n_dcn * (0.20 * dcn_h_m * well_span_dcn * 25.0)
    G_dcn_d = G_dcn_k * 1.1

    G_self_k = self_fl_k * A_fl + self_la_k * A_la + G_dcn_k
    G_self_d = self_fl_d * A_fl + self_la_d * A_la + G_dcn_d
    G_fin_k = fin_fl_k * A_fl + fin_la_k * A_la
    G_fin_d = fin_fl_d * A_fl + fin_la_d * A_la
    G_tot_k = G_self_k + G_fin_k
    G_tot_d = G_self_d + G_fin_d
    Q_tot_k = q_live_k * A_loaded
    Q_tot_d = q_live_d * A_loaded

    self_gk = round(G_self_k / A_well, 4)
    self_gd = round(G_self_d / A_well, 4)
    finish_gk = round(G_fin_k / A_well, 4)
    finish_gd = round(G_fin_d / A_well, 4)
    total_gk = round(G_tot_k / A_well, 4)
    total_gd = round(G_tot_d / A_well, 4)
    qk_eq = round(Q_tot_k / A_well, 4)
    qd_eq = round(Q_tot_d / A_well, 4)

    return {
        "self_gk": self_gk,
        "self_gd": self_gd,
        "finish_gk": finish_gk,
        "finish_gd": finish_gd,
        "total_gk": total_gk,
        "total_gd": total_gd,
        "qk": qk_eq,
        "qd": qd_eq,
        "stair_type_code": stype,
        "stair_type_name": stype_name,
        "A_well_m2": round(A_well, 2),
        "A_flight_m2": round(A_fl, 2),
        "A_landing_m2": round(A_la, 2),
        "A_void_m2": round(A_void, 2),
        "n_dcn": n_dcn,
        "has_landing_beam": bool(n_dcn > 0),
        "gk_eq_kN_m2": round(total_gk, 2),
        "gd_eq_kN_m2": round(total_gd, 2),
        "qk_eq_kN_m2": round(qk_eq, 2),
        "qd_eq_kN_m2": round(qd_eq, 2),
        "G_tot_k_kN": round(G_tot_k, 1),
        "G_tot_d_kN": round(G_tot_d, 1),
        "Q_tot_k_kN": round(Q_tot_k, 1),
        "Q_tot_d_kN": round(Q_tot_d, 1),
        "P_std_kN": round(G_tot_k + Q_tot_k, 1),
        "P_des_kN": round(G_tot_d + Q_tot_d, 1),
        "transfer_desc": transfer_desc,
    }



def calc_live_load_reduction_psi_n(n_stories: int, avg_trib_area_m2: float = 18.0) -> float:
    """
    Tính hệ số giảm hoạt tải theo số tầng ψ_n (Điều 8.3.3 — TCVN 2737:2023) cho cột và móng:
    - Với n <= 1 tầng: ψ_n = 1.0 (không giảm).
    - Với n >= 2 tầng: ψ_A1 = min(1.0, 0.4 + 0.6/√(A/9)); ψ_n = 0.4 + (ψ_A1 - 0.4)/√n (kẹp trong [0.5, 1.0]).
    """
    if n_stories <= 1:
        return 1.0
    a_ratio = max(1.0, float(avg_trib_area_m2) / 9.0)
    psi_a1 = min(1.0, 0.4 + 0.6 / math.sqrt(a_ratio))
    psi_n = 0.4 + (psi_a1 - 0.4) / math.sqrt(float(n_stories))
    return round(min(1.0, max(0.50, psi_n)), 3)