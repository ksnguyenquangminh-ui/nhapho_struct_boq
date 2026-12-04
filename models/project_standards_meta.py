"""Phân cấp công trình (TT 34/2026/TT-BXD), quy ước đặt tên mặt bằng tầng và siêu dữ liệu Giằng móng / Đà kiềng."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple
from models.project_submodels import StoryConfig

BUILDING_GRADE_ORDER = ["Cấp IV", "Cấp III", "Cấp II", "Cấp I", "Cấp Đặc biệt"]


BUILDING_GRADE_OPTIONS = ["Tự động theo quy mô", "Cấp IV", "Cấp III", "Cấp II", "Cấp I"]


def classify_building_grade_tt34(info: "ProjectInfo"):
    """
    Tự động xác định Cấp công trình theo Mục 2.1.1 — Bảng 2 — Phụ lục II,
    Thông tư số 34/2026/TT-BXD (ban hành 25/06/2026, hiệu lực 01/07/2026).
    """
    raw_n_st = max(1, int(info.num_stories))
    # Ghi chú Bảng 2 TT 34/2026/TT-BXD: Tầng tum/mái có diện tích xây dựng có mái <= 30% S mái không tính vào số tầng cao
    footprint_a = max(float(info.grid.footprint_area_m2), 1e-6)
    tum_excluded = False
    if raw_n_st >= 2 and info.stories and info.stories[-1].is_roof:
        top_st = info.stories[-1]
        top_enclosed_a = sum(
            lx * ly
            for ix, lx in enumerate(info.grid.x_spans_m)
            for iy, ly in enumerate(info.grid.y_spans_m)
            if info.get_bay_mode(top_st, ix, iy) in ("Sàn chính", "Cầu thang")
        )
        if top_enclosed_a <= 0.30 * footprint_a + 1e-6:
            tum_excluded = True
    n_st = max(1, raw_n_st - 1) if tum_excluded else raw_n_st

    # Chiều cao công trình H tính đến điểm cao nhất (kể cả tường chắn mái parapet_height_m)
    parapet_h = max(0.0, float(getattr(info, "parapet_height_m", 0.0) or 0.0))
    total_h = round(float(info.total_height_m) + parapet_h, 2)

    # Tổng diện tích sàn có mái phục vụ phân cấp (không tính ô Sân thượng hở không mái)
    enclosed_s = 0.0
    for s_cfg in info.stories:
        for ix, lx in enumerate(info.grid.x_spans_m):
            for iy, ly in enumerate(info.grid.y_spans_m):
                if info.get_bay_mode(s_cfg, ix, iy) in ("Sàn chính", "Cầu thang"):
                    enclosed_s += lx * ly
        if not s_cfg.is_roof:
            enclosed_s += info.grid.total_width_m * (
                max(0.0, float(s_cfg.front_cantilever_m)) + max(0.0, float(s_cfg.rear_cantilever_m))
            )
    total_s = round(enclosed_s if enclosed_s > 0.0 else float(info.total_floor_area_m2), 2)
    all_spans = list(info.grid.x_spans_m) + list(info.grid.y_spans_m)
    max_span = max(all_spans) if all_spans else 0.0
    max_cant = max(
        [
            max(
                float(getattr(s, "front_cantilever_m", 0.0) or 0.0),
                float(getattr(s, "rear_cantilever_m", 0.0) or 0.0),
            )
            for s in info.stories
        ]
        or [0.0]
    )
    # Ghi chú 2l Bảng 2: kết cấu công xôn lấy giá trị nhịp bằng 50% giá trị quy định trong Bảng 2
    eff_span = max(max_span, 2.0 * max_cant)

    # a) Chiều cao công trình H (m): <=6 (IV), >6..28 (III), >28..75 (II), >75..H* (I), >H* (Đặc biệt)
    if total_h <= 6.0:
        g_h = "Cấp IV"
    elif total_h <= 28.0:
        g_h = "Cấp III"
    elif total_h <= 75.0:
        g_h = "Cấp II"
    elif total_h <= 200.0:
        g_h = "Cấp I"
    else:
        g_h = "Cấp Đặc biệt"

    # b) Số tầng cao: 1 (IV), 2..7 (III), 8..24 (II), 25..50 (I), >50 (Đặc biệt)
    if n_st <= 1:
        g_n = "Cấp IV"
    elif n_st <= 7:
        g_n = "Cấp III"
    elif n_st <= 24:
        g_n = "Cấp II"
    elif n_st <= 50:
        g_n = "Cấp I"
    else:
        g_n = "Cấp Đặc biệt"

    # c) Tổng diện tích sàn (m²): <1.000 (IV), 1.000..10.000 (III), >10.000..30.000 (II), >30.000 (I)
    if total_s < 1000.0:
        g_s = "Cấp IV"
    elif total_s <= 10000.0:
        g_s = "Cấp III"
    elif total_s <= 30000.0:
        g_s = "Cấp II"
    else:
        g_s = "Cấp I"

    # d) Nhịp kết cấu lớn nhất (m): <15 (IV), 15..<50 (III), 50..<100 (II), 100..200 (I), >200 (Đặc biệt)
    if eff_span < 15.0:
        g_l = "Cấp IV"
    elif eff_span < 50.0:
        g_l = "Cấp III"
    elif eff_span < 100.0:
        g_l = "Cấp II"
    elif eff_span <= 200.0:
        g_l = "Cấp I"
    else:
        g_l = "Cấp Đặc biệt"

    span_txt = f"{max_span:.2f} m" if max_span >= 2.0 * max_cant else f"{max_span:.2f} m (công xôn {max_cant:.2f} m)"
    criteria = [
        ("Số tầng cao (tầng nổi)", f"{n_st} tầng" + (" (trừ tum/mái ≤ 30%)" if tum_excluded else ""), g_n),
        ("Chiều cao công trình H (kể chắn mái)", f"{total_h:.2f} m", g_h),
        ("Tổng diện tích sàn có mái ∑S", f"{total_s:,.2f} m²", g_s),
        ("Nhịp kết cấu lớn nhất Lmax", span_txt, g_l),
    ]
    best_idx = max(BUILDING_GRADE_ORDER.index(c[2]) for c in criteria)
    auto_grade = BUILDING_GRADE_ORDER[best_idx]
    governing = [c[0] for c in criteria if c[2] == auto_grade]
    return auto_grade, criteria, governing


def resolve_effective_building_grade(info: "ProjectInfo") -> str:
    """Trả về cấp công trình hiệu lực đang áp dụng cho hồ sơ (theo TT 34/2026/TT-BXD)."""
    auto_grade, _, _ = classify_building_grade_tt34(info)
    raw = getattr(info, "building_grade", "Tự động theo quy mô")
    if not raw or raw == "Tự động theo quy mô" or raw not in BUILDING_GRADE_ORDER:
        return auto_grade
    return raw


def make_default_story_name(story_index: int) -> str:
    """Tên tầng chuẩn thống nhất: Tầng 1, Tầng 2, Tầng 3, ... (không dùng Tầng Trệt / Lầu X)."""
    return f"Tầng {int(story_index) + 1}"


def get_story_slab_level_name(stories: List[StoryConfig], story_index: int) -> str:
    """
    Tên mặt bằng Dầm – Sàn nằm tại ĐỈNH của đợt cột `story_index`:
    - Đợt cột Tầng 1 (idx=0) -> Sàn Tầng 2 (+3.80)
    - Đợt cột Tầng 2 (idx=1) -> Sàn Tầng 3 (+7.20)
    - Đợt cột Tầng 3 (idx=2) -> Sàn Tầng 4 (+10.60)
    - Đợt cột Tầng N (idx=N-1, trên cùng) -> Tầng Mái (+H)
    """
    if not stories or story_index < 0 or story_index >= len(stories):
        return ""
    if story_index == len(stories) - 1:
        return "Tầng Mái"
    return str(stories[story_index + 1].name).strip() or make_default_story_name(story_index + 1)


def get_story_scope_note(stories: List[StoryConfig], story_index: int) -> str:
    """Ghi chú phạm vi chiều cao mỗi tầng (VD: Tầng 1 → Tầng 2, ..., Tầng 4 → Tầng Mái)."""
    if not stories or story_index < 0 or story_index >= len(stories):
        return ""
    cur_name = str(stories[story_index].name).strip() or make_default_story_name(story_index)
    if story_index + 1 < len(stories):
        nxt_name = str(stories[story_index + 1].name).strip() or make_default_story_name(story_index + 1)
        return f"{cur_name} → {nxt_name}"
    return f"{cur_name} → Tầng Mái"


WIND_SIDE_EXPOSURE_OPTIONS = [
    "Độc lập (không che chắn)",
    "Liền kề 1 bên",
    "Liền kề 2 bên",
]


def get_effective_tie_beam_dims(info: "ProjectInfo") -> Tuple[int, int]:
    """Lấy tiết diện Giằng móng / Đà kiềng hiệu lực (b_mm, h_mm) đồng bộ từ SoilConfig & foundation_layout."""
    soil = getattr(info, "soil", None)
    if soil is None:
        return 200, 350
    b_mm = int(getattr(soil, "tie_beam_b_mm", 200) or 200)
    h_mm = int(getattr(soil, "tie_beam_h_mm", 350) or 350)
    lay = getattr(soil, "foundation_layout", None)
    if isinstance(lay, dict):
        if b_mm == 200 and h_mm == 350:
            lb = int(lay.get("tie_beam_b_mm", 0) or 0)
            lh = int(lay.get("tie_beam_h_mm", 0) or 0)
            if lb >= 150 and lh >= 200 and (lb != 200 or lh != 400):
                b_mm, h_mm = lb, lh
    return max(150, b_mm), max(200, h_mm)


TIE_BEAM_DIRECTION_OPTIONS: List[str] = [
    "Cả 2 phương (X & Y)",
    "Chỉ phương ngang X",
    "Chỉ phương dọc Y",
]


TIE_BEAM_PLACEMENT_OPTIONS: List[str] = [
    "Giằng móng (đỉnh đài/móng)",
    "Đà kiềng (cốt ±0.00)",
    "Cả hai (Giằng móng đỉnh đài + Đà kiềng ±0.00)",
]


def get_tie_beam_role_meta(info: "ProjectInfo") -> Dict[str, Any]:
    """Phân tách rõ vai trò & cao độ Giằng móng (đỉnh đài/móng) vs Đà kiềng (cốt ±0.00)."""
    soil = getattr(info, "soil", None)
    enabled = bool(getattr(soil, "tie_beam_enabled", True)) if soil is not None else True
    neck_h = max(0.0, float(getattr(soil, "foundation_neck_height_m", 1.0) or 0.0)) if soil is not None else 0.0
    raw_place = str(getattr(soil, "tie_beam_placement", "") or "").strip() if soil is not None else ""
    if raw_place not in TIE_BEAM_PLACEMENT_OPTIONS:
        raw_place = TIE_BEAM_PLACEMENT_OPTIONS[0]

    has_gm = enabled and (raw_place.startswith("Giằng móng") or raw_place.startswith("Cả hai"))
    has_dk = enabled and (raw_place.startswith("Đà kiềng") or raw_place.startswith("Cả hai"))
    if enabled and neck_h <= 1e-4:
        # Khi không có cổ móng (đỉnh đài nằm ngay sát cốt ±0.00), giằng móng kiêm đà kiềng
        has_gm = True
        has_dk = False

    if has_gm and has_dk:
        short_code = "GM+ĐK"
        display_name = "Giằng móng + Đà kiềng"
        plan_label = "Giằng móng"
        level_desc = f"Giằng móng đỉnh đài (-{neck_h:.2f}m) + Đà kiềng (±0.00m)"
    elif has_gm:
        short_code = "GM"
        display_name = "Giằng móng"
        plan_label = "Giằng móng"
        level_desc = f"Cốt đỉnh đài/móng (-{neck_h:.2f}m)" if neck_h > 1e-4 else "Cốt đỉnh đài/móng (±0.00m)"
    else:
        short_code = "ĐK"
        display_name = "Đà kiềng"
        plan_label = "Đà kiềng"
        level_desc = "Cốt nền Tầng 1 (±0.00m)"

    raw_dir = str(getattr(soil, "tie_beam_directions", "") or "").strip() if soil is not None else ""
    if raw_dir not in TIE_BEAM_DIRECTION_OPTIONS:
        raw_dir = TIE_BEAM_DIRECTION_OPTIONS[0]
    include_x = enabled and (raw_dir in ("Cả 2 phương (X & Y)", "Chỉ phương ngang X"))
    include_y = enabled and (raw_dir in ("Cả 2 phương (X & Y)", "Chỉ phương dọc Y"))
    if soil is not None and str(getattr(soil, "foundation_type", "")) == "Móng băng":
        include_y = False

    return {
        "enabled": enabled,
        "placement": raw_place,
        "directions": raw_dir,
        "include_x": include_x,
        "include_y": include_y,
        "has_foundation_tie": has_gm,
        "has_ground_tie": has_dk,
        "short_code": short_code,
        "display_name": display_name,
        "plan_label": plan_label,
        "level_desc": level_desc,
    }


