"""Trợ lý đề xuất & áp dụng tăng tiết diện tự động cho Cột / Dầm khi chuyển vị (Bước 3) hoặc chịu lực (Bước 4) không đạt."""

from dataclasses import dataclass, field
import math
import re
from typing import Any, Dict, List, Tuple

from models.project_model import ProjectInfo, WIND_SIDE_EXPOSURE_OPTIONS

# Thang tiết diện chuẩn thi công nhà phố Việt Nam (b_mm, h_mm)
COLUMN_SECTION_LADDER: List[Tuple[int, int]] = [
    (200, 200),
    (200, 250),
    (200, 300),
    (220, 300),
    (220, 350),
    (250, 350),
    (250, 400),
    (300, 400),
    (300, 450),
    (300, 500),
    (350, 500),
]

MAIN_BEAM_SECTION_LADDER: List[Tuple[int, int]] = [
    (200, 300),
    (200, 350),
    (200, 400),
    (220, 450),
    (220, 500),
    (250, 500),
    (250, 550),
    (250, 600),
    (300, 600),
]

LONG_BEAM_SECTION_LADDER: List[Tuple[int, int]] = [
    (200, 250),
    (200, 300),
    (200, 350),
    (220, 400),
    (220, 450),
    (250, 450),
    (250, 500),
]


@dataclass
class SectionUpsizeChange:
    element_kind: str        # "Cột" | "Dầm chính" | "Dầm dọc" | "Dầm phụ"
    story_index: int
    story_name: str
    target_key: str          # axis_label (Cột) hoặc StoryBeam.label / beam_id (Dầm)
    display_id: str
    old_b_mm: int
    old_h_mm: int
    new_b_mm: int
    new_h_mm: int
    reason: str = ""


@dataclass
class SectionUpsizePlan:
    source: str              # "drift" | "column_design" | "beam_design"
    summary: str
    changes: List[SectionUpsizeChange] = field(default_factory=list)

    @property
    def has_changes(self) -> bool:
        return bool(self.changes)


def _step_up_ladder(
    cur_b: int,
    cur_h: int,
    ladder: List[Tuple[int, int]],
    steps: int = 1,
    min_area_mm2: float = 0.0,
) -> Tuple[int, int]:
    """Chọn bậc tiết diện kế tiếp từ thang chuẩn sao cho b >= cur_b, h >= cur_h và diện tích đạt yêu cầu."""
    cur_area = cur_b * cur_h
    candidates = [
        (b, h)
        for (b, h) in ladder
        if b >= cur_b and h >= cur_h and (b * h > cur_area) and (b * h >= min_area_mm2)
    ]
    if not candidates:
        candidates = [(b, h) for (b, h) in ladder if b * h > max(cur_area, min_area_mm2)]
    if not candidates:
        return ladder[-1]
    idx = min(max(0, steps - 1), len(candidates) - 1)
    return candidates[idx]


def _extract_axis_from_col_id(col_id: str) -> str:
    m = re.match(r"^C([^-]+-[^-]+)-T\d+$", str(col_id).strip())
    return m.group(1) if m else ""


def _strip_story_suffix(beam_id: str) -> str:
    return re.sub(r"-T\d+$", "", str(beam_id).strip())


def apply_urban_wind_preset(info: ProjectInfo, preset_code: str) -> str:
    """Áp nhanh bối cảnh đô thị cho tải trọng gió phương X (nhà phố liền kề 2 bên / nhà góc / độc lập)."""
    code = str(preset_code).strip().lower()
    h_def = round(max(3.5, info.total_height_m - 3.0), 1)
    if code == "terraced_2":
        info.wind_side_exposure = WIND_SIDE_EXPOSURE_OPTIONS[2]  # "Liền kề 2 bên"
        info.wind_neighbor_height_m = h_def
        info.wind_neighbor_left_height_m = h_def
        info.wind_neighbor_right_height_m = h_def
        return f"Đã chuyển sang **Nhà phố liền kề 2 bên** (nhà bên Trái = {h_def:.1f} m, nhà bên Phải = {h_def:.1f} m)."
    if code == "corner_1":
        info.wind_side_exposure = WIND_SIDE_EXPOSURE_OPTIONS[1]  # "Liền kề 1 bên"
        info.wind_neighbor_height_m = h_def
        info.wind_neighbor_one_side = "left"
        info.wind_neighbor_left_height_m = h_def
        info.wind_neighbor_right_height_m = 0.0
        return f"Đã chuyển sang **Nhà góc — Liền kề 1 bên** (nhà bên Trái = {h_def:.1f} m, hông Phải thoáng)."
    info.wind_side_exposure = WIND_SIDE_EXPOSURE_OPTIONS[0]      # "Độc lập (không che chắn)"
    info.wind_neighbor_height_m = 0.0
    info.wind_neighbor_left_height_m = 0.0
    info.wind_neighbor_right_height_m = 0.0
    return "Đã chuyển sang **Nhà độc lập (chịu 100% gió hông & gió mặt tiền)**."


def _enforce_column_vertical_continuity(
    info: ProjectInfo,
    col_targets: Dict[Tuple[int, str], Tuple[int, int, str]],
) -> None:
    """Bảo đảm cột tầng dưới luôn có b, h >= cột tầng trên cùng trục (không giật ngược)."""
    n_st = len(info.stories)
    axes = sorted({ax for (_, ax) in col_targets.keys()})
    for ax in axes:
        req_b, req_h = 0, 0
        for s_idx in range(n_st - 1, -1, -1):
            st = info.stories[s_idx]
            cur_sec = st.column_sections.get(ax, [info.preliminary.col_b_mm, info.preliminary.col_h_mm])
            cur_b, cur_h = int(cur_sec[0]), int(cur_sec[1])
            if (s_idx, ax) in col_targets:
                tb, th, reason = col_targets[(s_idx, ax)]
                nb, nh = max(tb, req_b), max(th, req_h)
                col_targets[(s_idx, ax)] = (nb, nh, reason)
                req_b, req_h = nb, nh
            elif req_b > cur_b or req_h > cur_h:
                nb, nh = max(cur_b, req_b), max(cur_h, req_h)
                col_targets[(s_idx, ax)] = (nb, nh, "Đồng bộ tầng dưới ≥ tầng trên")
                req_b, req_h = nb, nh
            else:
                req_b, req_h = cur_b, cur_h


def suggest_drift_upsize_plan(info: ProjectInfo, full_res: Any) -> SectionUpsizePlan:
    """Đề xuất tăng tiết diện Cột & Dầm khi chuyển vị ngang đỉnh (H/500) hoặc độ lệch tầng (h_i/300) không đạt."""
    drift_x_ok = bool(getattr(full_res, "drift_x_ok", True))
    drift_y_ok = bool(getattr(full_res, "drift_y_ok", True))
    lim = max(1.0, float(getattr(full_res, "drift_limit_mm", 30.0) or 30.0))
    dx = float(getattr(full_res, "max_drift_x_mm", 0.0) or 0.0)
    dy = float(getattr(full_res, "max_drift_y_mm", 0.0) or 0.0)

    if drift_x_ok and drift_y_ok and dx <= lim and dy <= lim:
        return SectionUpsizePlan(source="drift", summary="Chuyển vị ngang cả 2 phương đã đạt giới hạn H/500.")

    ratio_x = dx / lim if not drift_x_ok or dx > lim else 1.0
    ratio_y = dy / lim if not drift_y_ok or dy > lim else 1.0
    max_ratio = max(ratio_x, ratio_y)
    # Độ cứng EI tỉ lệ với h^3 -> cần tăng 1 bậc nếu vượt <1.45x, 2 bậc nếu <2.1x, 3 bậc nếu >=2.1x
    col_steps = 1 if max_ratio < 1.45 else (2 if max_ratio < 2.10 else 3)
    beam_steps = 1 if max_ratio < 1.80 else 2

    changes: List[SectionUpsizeChange] = []
    col_targets: Dict[Tuple[int, str], Tuple[int, int, str]] = {}

    # 1. Tăng tiết diện cột các tầng (ưu tiên mạnh ở 60% tầng dưới, tăng nhẹ tầng trên)
    n_st = len(info.stories)
    lower_cut = max(1, int(math.ceil(n_st * 0.65)))
    for s_idx, story in enumerate(info.stories):
        st_steps = col_steps if s_idx < lower_cut else max(1, col_steps - 1)
        for ax, sec in story.column_sections.items():
            cb, ch = int(sec[0]), int(sec[1])
            nb, nh = _step_up_ladder(cb, ch, COLUMN_SECTION_LADDER, steps=st_steps)
            if (nb, nh) != (cb, ch):
                col_targets[(s_idx, ax)] = (
                    nb,
                    nh,
                    f"Tăng độ cứng khung chống chuyển vị ({dx:.1f}/{lim:.1f} mm)",
                )

    _enforce_column_vertical_continuity(info, col_targets)
    for (s_idx, ax), (nb, nh, reason) in sorted(col_targets.items()):
        story = info.stories[s_idx]
        cb, ch = story.column_sections.get(ax, [info.preliminary.col_b_mm, info.preliminary.col_h_mm])
        if (nb, nh) != (int(cb), int(ch)):
            changes.append(
                SectionUpsizeChange(
                    element_kind="Cột",
                    story_index=s_idx,
                    story_name=story.name,
                    target_key=ax,
                    display_id=f"C{ax}-T{s_idx + 1}",
                    old_b_mm=int(cb),
                    old_h_mm=int(ch),
                    new_b_mm=nb,
                    new_h_mm=nh,
                    reason=reason,
                )
            )

    # 2. Nếu vượt độ cứng đáng kể (>1.25x), tăng thêm chiều cao dầm khung theo phương không đạt
    if max_ratio >= 1.25:
        for s_idx, story in enumerate(info.stories):
            for bm in story.beams:
                if not bm.active or bm.is_secondary:
                    continue
                if bm.beam_type == "Dầm chính" and ratio_x > 1.0:
                    nb, nh = _step_up_ladder(bm.b_mm, bm.h_mm, MAIN_BEAM_SECTION_LADDER, steps=beam_steps)
                    if (nb, nh) != (bm.b_mm, bm.h_mm):
                        changes.append(
                            SectionUpsizeChange(
                                element_kind="Dầm chính",
                                story_index=s_idx,
                                story_name=story.name,
                                target_key=bm.label,
                                display_id=f"{bm.label}-T{s_idx + 1}",
                                old_b_mm=bm.b_mm,
                                old_h_mm=bm.h_mm,
                                new_b_mm=nb,
                                new_h_mm=nh,
                                reason="Tăng độ cứng dầm ngang khung X giảm chuyển vị đỉnh",
                            )
                        )
                elif bm.beam_type == "Dầm dọc" and ratio_y > 1.0:
                    nb, nh = _step_up_ladder(bm.b_mm, bm.h_mm, LONG_BEAM_SECTION_LADDER, steps=beam_steps)
                    if (nb, nh) != (bm.b_mm, bm.h_mm):
                        changes.append(
                            SectionUpsizeChange(
                                element_kind="Dầm dọc",
                                story_index=s_idx,
                                story_name=story.name,
                                target_key=bm.label,
                                display_id=f"{bm.label}-T{s_idx + 1}",
                                old_b_mm=bm.b_mm,
                                old_h_mm=bm.h_mm,
                                new_b_mm=nb,
                                new_h_mm=nh,
                                reason="Tăng độ cứng dầm dọc khung Y giảm chuyển vị đỉnh",
                            )
                        )

    n_col = sum(1 for c in changes if c.element_kind == "Cột")
    n_bm = len(changes) - n_col
    summary = (
        f"Đề xuất tăng tiết diện **{n_col} đoạn cột** và **{n_bm} đoạn dầm** "
        f"(hệ số vượt chuyển vị {max_ratio:.2f}× giới hạn H/500)."
    )
    return SectionUpsizePlan(source="drift", summary=summary, changes=changes)


def suggest_failed_columns_upsize_plan(
    info: ProjectInfo,
    column_results: List[Dict[str, Any]],
) -> SectionUpsizePlan:
    """Đề xuất tăng tiết diện riêng cho các cột KHÔNG ĐẠT ở Bước 4 (tự bảo toàn cột dưới ≥ cột trên)."""
    story_idx_by_name = {s.name: i for i, s in enumerate(info.stories)}
    col_targets: Dict[Tuple[int, str], Tuple[int, int, str]] = {}

    for r in column_results or []:
        if str(r.get("overall_status", "ĐẠT")) == "ĐẠT":
            continue
        st_name = str(r.get("story_name", ""))
        s_idx = story_idx_by_name.get(st_name, -1)
        if s_idx < 0:
            continue
        ax = str(r.get("axis_label", "") or _extract_axis_from_col_id(str(r.get("col_id", "")))).strip()
        if not ax:
            continue
        cb = int(r.get("b_mm", 200) or 200)
        ch = int(r.get("h_mm", 300) or 300)
        as_req = float(r.get("As_total_req_mm2", 0.0) or 0.0)
        mu_pct = float(r.get("mu_total_pct", 0.0) or 0.0)

        # Mục tiêu đưa hàm lượng thép cột về <= 3.0% (an toàn dưới ngưỡng 4.0% TCVN)
        min_area = (as_req / 0.030) if as_req > 0 else (cb * ch * 1.25)
        steps = 2 if mu_pct >= 4.5 else 1
        nb, nh = _step_up_ladder(cb, ch, COLUMN_SECTION_LADDER, steps=steps, min_area_mm2=min_area)
        if (nb, nh) != (cb, ch):
            col_targets[(s_idx, ax)] = (
                nb,
                nh,
                f"Không đạt (μ={mu_pct:.2f}%, As_yc={as_req:.0f} mm²)",
            )

    if not col_targets:
        return SectionUpsizePlan(source="column_design", summary="Toàn bộ cột đã đạt yêu cầu chịu lực.")

    _enforce_column_vertical_continuity(info, col_targets)
    changes: List[SectionUpsizeChange] = []
    for (s_idx, ax), (nb, nh, reason) in sorted(col_targets.items()):
        story = info.stories[s_idx]
        cb, ch = story.column_sections.get(ax, [info.preliminary.col_b_mm, info.preliminary.col_h_mm])
        if (nb, nh) != (int(cb), int(ch)):
            changes.append(
                SectionUpsizeChange(
                    element_kind="Cột",
                    story_index=s_idx,
                    story_name=story.name,
                    target_key=ax,
                    display_id=f"C{ax}-T{s_idx + 1}",
                    old_b_mm=int(cb),
                    old_h_mm=int(ch),
                    new_b_mm=nb,
                    new_h_mm=nh,
                    reason=reason,
                )
            )

    summary = f"Đề xuất nâng tiết diện **{len(changes)} đoạn cột** (đã tự đồng bộ cột tầng dưới ≥ tầng trên)."
    return SectionUpsizePlan(source="column_design", summary=summary, changes=changes)


def suggest_failed_beams_upsize_plan(
    info: ProjectInfo,
    beam_results: List[Dict[str, Any]],
) -> SectionUpsizePlan:
    """Đề xuất tăng tiết diện riêng cho các dầm KHÔNG ĐẠT ở Bước 4."""
    story_idx_by_name = {s.name: i for i, s in enumerate(info.stories)}
    changes: List[SectionUpsizeChange] = []
    seen: set[Tuple[int, str]] = set()

    for r in beam_results or []:
        if str(r.get("overall_status", "ĐẠT")) == "ĐẠT":
            continue
        st_name = str(r.get("story_name", ""))
        s_idx = story_idx_by_name.get(st_name, -1)
        if s_idx < 0:
            continue
        bid = str(r.get("beam_id", ""))
        base_lbl = _strip_story_suffix(bid)
        story = info.stories[s_idx]

        matched_bm = next(
            (b for b in story.beams if b.beam_id == bid or b.label == bid or b.label == base_lbl or b.beam_id == base_lbl),
            None,
        )
        if matched_bm is None:
            continue
        key = (s_idx, matched_bm.label)
        if key in seen:
            continue
        seen.add(key)

        btype = str(r.get("beam_type", matched_bm.beam_type))
        ladder = LONG_BEAM_SECTION_LADDER if btype == "Dầm dọc" else MAIN_BEAM_SECTION_LADDER
        max_am = max(
            float((r.get("top_left") or {}).get("alpha_m", 0.0) or 0.0),
            float((r.get("bot_mid") or {}).get("alpha_m", 0.0) or 0.0),
            float((r.get("top_right") or {}).get("alpha_m", 0.0) or 0.0),
        )
        steps = 2 if max_am > 0.45 else 1
        nb, nh = _step_up_ladder(matched_bm.b_mm, matched_bm.h_mm, ladder, steps=steps)
        if (nb, nh) != (matched_bm.b_mm, matched_bm.h_mm):
            changes.append(
                SectionUpsizeChange(
                    element_kind=btype,
                    story_index=s_idx,
                    story_name=story.name,
                    target_key=matched_bm.label,
                    display_id=bid or matched_bm.label,
                    old_b_mm=matched_bm.b_mm,
                    old_h_mm=matched_bm.h_mm,
                    new_b_mm=nb,
                    new_h_mm=nh,
                    reason=f"Không đạt (αm_max={max_am:.3f} / vượt hàm lượng hoặc cắt)",
                )
            )

    summary = (
        f"Đề xuất nâng tiết diện **{len(changes)} đoạn dầm** không đạt khả năng chịu lực."
        if changes
        else "Toàn bộ dầm đã đạt yêu cầu chịu lực."
    )
    return SectionUpsizePlan(source="beam_design", summary=summary, changes=changes)


def apply_section_upsize_plan(info: ProjectInfo, plan: SectionUpsizePlan) -> Dict[str, int]:
    """Áp dụng trực tiếp phương án tăng tiết diện vào ProjectInfo (Tab 1) và đồng bộ sơ bộ."""
    n_cols, n_beams = 0, 0
    for ch in plan.changes:
        if not (0 <= ch.story_index < len(info.stories)):
            continue
        story = info.stories[ch.story_index]
        if ch.element_kind == "Cột":
            story.column_sections[ch.target_key] = [int(ch.new_b_mm), int(ch.new_h_mm)]
            n_cols += 1
            if ch.story_index == 0:
                info.preliminary.col_b_mm = max(int(info.preliminary.col_b_mm), int(ch.new_b_mm))
                info.preliminary.col_h_mm = max(int(info.preliminary.col_h_mm), int(ch.new_h_mm))
        else:
            for bm in story.beams:
                if bm.label == ch.target_key or bm.beam_id == ch.target_key:
                    bm.b_mm = int(ch.new_b_mm)
                    bm.h_mm = int(ch.new_h_mm)
                    n_beams += 1
                    if bm.beam_type == "Dầm chính":
                        info.preliminary.main_beam_b_mm = max(int(info.preliminary.main_beam_b_mm), bm.b_mm)
                        info.preliminary.main_beam_h_mm = max(int(info.preliminary.main_beam_h_mm), bm.h_mm)
                    elif bm.beam_type == "Dầm dọc":
                        info.preliminary.long_beam_b_mm = max(int(info.preliminary.long_beam_b_mm), bm.b_mm)
                        info.preliminary.long_beam_h_mm = max(int(info.preliminary.long_beam_h_mm), bm.h_mm)
                    break
    return {"columns_updated": n_cols, "beams_updated": n_beams}
