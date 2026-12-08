"""Sanity Guard Bước 1 & Trợ lý Tối ưu Tiết diện 1 chạm cho nhánh Nhà phố BTCT (TCVN 5574:2018 / 9362 / 9386)."""

from __future__ import annotations

import dataclasses
import logging
from typing import Any, Dict, List, Optional, Tuple

from core.design.section_upsizer import (
    SectionUpsizeChange,
    SectionUpsizePlan,
    apply_section_upsize_plan,
    suggest_drift_upsize_plan,
    suggest_failed_beams_upsize_plan,
    suggest_failed_columns_upsize_plan,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults

logger = logging.getLogger(__name__)


def _to_record_dict(item: Any) -> Dict[str, Any]:
    if isinstance(item, dict):
        d = dict(item)
    elif dataclasses.is_dataclass(item):
        d = dataclasses.asdict(item)
    elif hasattr(item, "__dict__"):
        d = dict(vars(item))
    else:
        return {}
    if "overall_status" not in d and "status" in d:
        d["overall_status"] = d["status"]
    if "col_id" not in d and "column_id" in d:
        d["col_id"] = d["column_id"]
    if "story" not in d and "story_name" in d:
        d["story"] = d["story_name"]
    return d


def _parse_col_bh(val: Any) -> Optional[Tuple[int, int]]:
    if isinstance(val, (tuple, list)) and len(val) >= 2:
        try:
            return int(val[0]), int(val[1])
        except Exception:
            return None
    if isinstance(val, dict):
        b = val.get("b_mm", val.get("b", 0))
        h = val.get("h_mm", val.get("h", 0))
        if b and h:
            return int(b), int(h)
    return None


def check_btct_sanity_guard(info: ProjectInfo) -> List[Dict[str, str]]:
    """Kiểm tra nhanh 7 nhóm cấu tạo & hợp lý kỹ thuật ở Bước 1 Nhà phố BTCT (trả về danh sách cảnh báo error/warning)."""
    alerts: List[Dict[str, str]] = []
    grid = getattr(info, "grid", None)
    stories = list(getattr(info, "stories", None) or [])
    n_st = len(stories)
    x_spans = [float(s) for s in (getattr(grid, "x_spans_m", None) or [4.5]) if float(s) > 0]
    y_spans = [float(s) for s in (getattr(grid, "y_spans_m", None) or [4.0]) if float(s) > 0]
    W_x = sum(x_spans) if x_spans else 4.5
    L_y = sum(y_spans) if y_spans else 12.0
    H_tot = sum(float(getattr(st, "height_m", 3.4) or 3.4) for st in stories) or 10.0

    # SG-BT-01: Độ mảnh tổng thể H / W_x
    slend = H_tot / max(W_x, 1.0)
    if slend > 6.0:
        alerts.append({
            "code": "SG-BT-01",
            "severity": "error",
            "title": f"Nhà quá mảnh theo phương ngang (H/Wx = {slend:.2f} > 6.0)",
            "detail": f"Tổng chiều cao H={H_tot:.1f}m trên bề rộng Wx={W_x:.2f}m dễ vượt chuyển vị đỉnh H/500 và P-Δ.",
            "fix": "Tăng kích thước cột phương X (h_c ≥ 350–450 mm) hoặc bố trí thêm vách cứng / lõi thang máy BTCT.",
        })
    elif slend > 4.5:
        alerts.append({
            "code": "SG-BT-01",
            "severity": "warning",
            "title": f"Nhà khá mảnh theo phương ngang (H/Wx = {slend:.2f} > 4.5)",
            "detail": f"H={H_tot:.1f}m, Wx={W_x:.2f}m — cần lưu ý kiểm tra độ lệch tầng gió & P-Δ ở Bước 3.",
            "fix": "Ưu tiên đặt chiều cao tiết diện cột (h) theo phương X và kiểm tra hiệu ứng che chắn gió đô thị.",
        })

    # SG-BT-02: Chiều dày sàn so với nhịp ngắn lớn nhất
    max_lx = max(x_spans) if x_spans else 4.5
    max_ly = max(y_spans) if y_spans else 4.5
    slab_thks: List[int] = []
    for st in stories:
        bt = getattr(st, "bay_thickness_mm", None) or {}
        for v in bt.values():
            try:
                if int(v) > 0:
                    slab_thks.append(int(v))
            except (TypeError, ValueError) as exc:
                logger.debug("Bỏ qua giá trị chiều dày sàn không hợp lệ %r: %s", v, exc)
    min_hs = min(slab_thks) if slab_thks else int(getattr(info, "slab_thickness_mm", 120) or 120)
    min_bay_short = max(min(max_lx, max_ly), 2.5)
    if min_hs < 90:
        alerts.append({
            "code": "SG-BT-02",
            "severity": "error",
            "title": f"Chiều dày bản sàn quá mỏng (hs = {min_hs} mm < 90 mm)",
            "detail": "Không đảm bảo chiều dày lớp bảo vệ 2 lớp thép và khả năng chống võng/nứt sàn nhà phố.",
            "fix": "Tăng chiều dày bản sàn lên tối thiểu 100–120 mm (hoặc 130–150 mm nếu nhịp ≥ 5.0 m).",
        })
    elif (min_bay_short * 1000.0) / max(min_hs, 1) > 40.0:
        alerts.append({
            "code": "SG-BT-02",
            "severity": "warning",
            "title": f"Bản sàn tương đối mảnh (L/hs = {(min_bay_short*1000.0)/min_hs:.1f} > 40)",
            "detail": f"Ô sàn nhịp ngắn {min_bay_short:.2f} m với dày hs={min_hs} mm dễ vượt độ võng dài hạn f_max.",
            "fix": "Tăng dày sàn thêm 10–20 mm hoặc thêm dầm phụ chia nhỏ ô sàn.",
        })

    # SG-BT-03: Chiều cao dầm chính & chiều rộng dầm
    min_hb_ratio = 1.0
    min_bb = 999
    for st in stories:
        for bm in (getattr(st, "beams", None) or []):
            b_mm = int(getattr(bm, "b_mm", 200) or 200)
            h_mm = int(getattr(bm, "h_mm", 350) or 350)
            b_dir = str(getattr(bm, "direction", "X") or "X").upper()
            span_ref = max_lx if b_dir == "X" else max_ly
            if b_mm < min_bb:
                min_bb = b_mm
            if span_ref > 0.5:
                min_hb_ratio = min(min_hb_ratio, (h_mm / 1000.0) / span_ref)
    if min_bb < 150:
        alerts.append({
            "code": "SG-BT-03",
            "severity": "error",
            "title": f"Bề rộng dầm quá nhỏ (b = {min_bb} mm < 150 mm)",
            "detail": "Không đủ khoảng hở rải 2 thanh thép chủ và đổ đầm bê tông theo TCVN 5574:2018.",
            "fix": "Nâng bề rộng dầm tối thiểu lên 200 mm (dầm phụ tối thiểu 150–200 mm).",
        })
    elif min_hb_ratio < (1.0 / 18.0):
        alerts.append({
            "code": "SG-BT-03",
            "severity": "warning",
            "title": f"Dầm chính hơi mảnh (h/L = 1/{1.0/max(min_hb_ratio, 1e-4):.1f} < 1/18)",
            "detail": "Dầm có nguy cơ võng vượt L/250 hoặc hàm lượng thép dọc quá cao tại Bước 4.",
            "fix": "Chọn chiều cao dầm chính sơ bộ h ≈ (1/12 ÷ 1/10)·L.",
        })

    # SG-BT-04: Kích thước cột, độ mảnh tầng 1 & liên tục chiều cao
    min_col_dim = 999
    max_col_slend = 0.0
    inverted_col = False
    prev_story_cols: Dict[str, Tuple[int, int]] = {}
    for idx_s, st in enumerate(stories):
        h_s_mm = float(getattr(st, "height_m", 3.4) or 3.4) * 1000.0
        csecs = getattr(st, "column_sections", None) or {}
        cur_map: Dict[str, Tuple[int, int]] = {}
        for k_c, v_c in csecs.items():
            bh = _parse_col_bh(v_c)
            if not bh:
                continue
            b_c, h_c = bh
            cur_map[str(k_c)] = (b_c, h_c)
            min_col_dim = min(min_col_dim, b_c, h_c)
            max_col_slend = max(max_col_slend, (0.7 * h_s_mm) / max(min(b_c, h_c), 1))
            if str(k_c) in prev_story_cols:
                pb, ph = prev_story_cols[str(k_c)]
                if (b_c * h_c) > (pb * ph):
                    inverted_col = True
        if cur_map:
            prev_story_cols = cur_map

    if min_col_dim < 200:
        alerts.append({
            "code": "SG-BT-04",
            "severity": "error",
            "title": f"Cột BTCT có cạnh nhỏ hơn 200 mm ({min_col_dim} mm)",
            "detail": "TCVN 5574:2018 khuyến nghị cột khung chịu lực nhà dân dụng có cạnh tối thiểu 200 mm.",
            "fix": "Tăng cạnh cột tối thiểu lên 200 mm (nhà ≥ 4 tầng nên từ 200×300 hoặc 220×350 mm).",
        })
    elif max_col_slend > 22.0 or inverted_col:
        msg_c = "Cột tầng trên lớn hơn cột tầng dưới (ngược quy tắc truyền lực)" if inverted_col else f"Độ mảnh cột l0/b = {max_col_slend:.1f} > 22"
        alerts.append({
            "code": "SG-BT-04",
            "severity": "warning",
            "title": f"Cấu tạo cột cần rà soát: {msg_c}",
            "detail": "Cột mảnh hoặc giật cấp ngược gây bất lợi cho uốn dọc η và liên kết nút khung.",
            "fix": "Đảm bảo tiết diện cột tầng dưới luôn lớn hơn hoặc bằng tầng trên.",
        })

    # SG-BT-05: Tầng hầm / Bán hầm
    bm = getattr(info, "basement", None)
    if bm is not None and bool(getattr(bm, "enabled", False)):
        wt = int(getattr(bm, "wall_thick_mm", 250) or 250)
        bs = int(getattr(bm, "bottom_slab_mm", 300) or 300)
        if wt < 200 or bs < 250:
            alerts.append({
                "code": "SG-BT-05",
                "severity": "error",
                "title": f"Vách/Đáy tầng hầm quá mỏng (Vách {wt} mm, Đáy {bs} mm)",
                "detail": "Tầng hầm yêu cầu vách ≥ 200 mm và bản đáy ≥ 250 mm để chống thấm và chịu áp lực đất/nước.",
                "fix": "Nâng chiều dày vách hầm ≥ 220–250 mm và bản đáy ≥ 300 mm.",
            })

    # SG-BT-06: Địa chất & Móng
    soil = getattr(info, "soil", None)
    if soil is not None:
        df = float(getattr(soil, "foundation_depth_m", 1.5) or 1.5)
        r0 = float(getattr(soil, "soil_bearing_R0_kPa", 120.0) or 120.0)
        ftype = str(getattr(soil, "foundation_type", "Móng cọc ép") or "")
        if df < 0.8:
            alerts.append({
                "code": "SG-BT-06",
                "severity": "error",
                "title": f"Chiều sâu chôn móng quá nông (Df = {df:.2f} m < 0.80 m)",
                "detail": "Chiều sâu đặt đáy móng không đủ neo thép cổ móng và dễ bị ảnh hưởng thời tiết/đào rãnh.",
                "fix": "Đặt chiều sâu chôn móng Df tối thiểu 1.2–1.5 m.",
            })
        elif ("đơn" in ftype.lower()) and (r0 < 100.0) and (n_st >= 3):
            alerts.append({
                "code": "SG-BT-06",
                "severity": "warning",
                "title": f"Móng đơn trên nền đất yếu (R0={r0:.0f} kPa) cho nhà {n_st} tầng",
                "detail": "Độ lún lệch có nguy cơ vượt [S]=80 mm theo TCVN 9362:2012.",
                "fix": "Cân nhắc chuyển sang Móng băng hoặc Móng cọc ép BTCT.",
            })

    # SG-BT-07: Động đất DCM
    seis = getattr(info, "seismic", None)
    if seis is not None and bool(getattr(seis, "enabled", False)):
        ag_r = float(getattr(seis, "agR_g", 0.08) or 0.08)
        if ag_r >= 0.08 and min_col_dim < 250 and min_col_dim < 999:
            alerts.append({
                "code": "SG-BT-07",
                "severity": "warning",
                "title": f"Động đất DCM (agR={ag_r:.3f}g) nhưng cạnh cột nhỏ nhất = {min_col_dim} mm < 250 mm",
                "detail": "TCVN 9386:2012 §5.4.1.2 khuyến nghị kích thước cột khung kháng chấn DCM tối thiểu 250 mm.",
                "fix": "Tăng tiết diện cột tối thiểu lên 250×250 hoặc 250×350 mm để thỏa kháng chấn DCM.",
            })

    return alerts


def build_btct_one_click_optimization_plan(
    info: ProjectInfo,
    results: ProjectResults,
    full_res: Any = None,
) -> Dict[str, Any]:
    """Tổng hợp 1 chạm kế hoạch nâng tiết diện từ Chuyển vị Bước 3 + Cột lỗi + Dầm lỗi Bước 4 (khử trùng lặp)."""
    plans: List[SectionUpsizePlan] = []
    if full_res is not None:
        p_dr = suggest_drift_upsize_plan(info, full_res)
        if p_dr.has_changes:
            plans.append(p_dr)
    col_dicts = [_to_record_dict(r) for r in (getattr(results, "column_results", None) or [])]
    if col_dicts:
        p_col = suggest_failed_columns_upsize_plan(info, col_dicts)
        if p_col.has_changes:
            plans.append(p_col)
    beam_dicts = [_to_record_dict(r) for r in (getattr(results, "beam_results", None) or [])]
    if beam_dicts:
        p_bm = suggest_failed_beams_upsize_plan(info, beam_dicts)
        if p_bm.has_changes:
            plans.append(p_bm)

    # Khử trùng lặp theo (element_kind, story_index, target_key), giữ tiết diện (new_b, new_h) lớn hơn
    merged: Dict[Tuple[str, int, str], SectionUpsizeChange] = {}
    for pl in plans:
        for ch in pl.changes:
            key = (ch.element_kind, ch.story_index, ch.target_key)
            if key not in merged:
                merged[key] = SectionUpsizeChange(
                    element_kind=ch.element_kind,
                    story_index=ch.story_index,
                    story_name=ch.story_name,
                    target_key=ch.target_key,
                    display_id=ch.display_id,
                    old_b_mm=ch.old_b_mm,
                    old_h_mm=ch.old_h_mm,
                    new_b_mm=ch.new_b_mm,
                    new_h_mm=ch.new_h_mm,
                    reason=ch.reason,
                )
            else:
                ex = merged[key]
                if (ch.new_b_mm * ch.new_h_mm) > (ex.new_b_mm * ex.new_h_mm):
                    ex.new_b_mm = ch.new_b_mm
                    ex.new_h_mm = ch.new_h_mm
                if ch.reason and ch.reason not in ex.reason:
                    ex.reason = f"{ex.reason}; {ch.reason}".strip("; ")

    changes = list(merged.values())
    n_col = sum(1 for c in changes if c.element_kind == "Cột")
    n_bm = sum(1 for c in changes if c.element_kind != "Cột")
    summary = (
        f"Đề xuất nâng 1 chạm {len(changes)} cấu kiện ({n_col} cột, {n_bm} dầm) để khắc phục lỗi chịu lực/chuyển vị."
        if changes
        else "Toàn bộ Dầm & Cột BTCT đã đạt hoặc chưa phát sinh đề xuất nâng tiết diện."
    )
    unified_plan = SectionUpsizePlan(source="one_click_btct", summary=summary, changes=changes)

    # Ghi nhận thêm các cấu kiện Sàn / Móng lỗi (nếu có) để kỹ sư nắm đủ
    extra_notes: List[str] = []
    bad_slabs = [s for s in (_to_record_dict(x) for x in (getattr(results, "slab_results", None) or [])) if str(s.get("overall_status", s.get("status", "ĐẠT"))) != "ĐẠT"]
    bad_fnds = [f for f in (_to_record_dict(x) for x in (getattr(results, "foundation_results", None) or [])) if str(f.get("overall_status", f.get("status", "ĐẠT"))) != "ĐẠT"]
    if bad_slabs:
        extra_notes.append(f"Còn {len(bad_slabs)} ô sàn chưa đạt — nên tăng chiều dày sàn thêm 10–20 mm tại Bước 1.")
    if bad_fnds:
        extra_notes.append(f"Còn {len(bad_fnds)} móng chưa đạt — rà lại R0 / sức chịu tải cọc hoặc tăng kích thước đài/đà kiềng.")

    return {
        "plan": unified_plan,
        "has_changes": unified_plan.has_changes,
        "column_changes": n_col,
        "beam_changes": n_bm,
        "summary": summary,
        "extra_notes": extra_notes,
        "rows": [
            {
                "Loại": c.element_kind,
                "Tầng": c.story_name,
                "Cấu kiện": c.display_id,
                "Tiết diện cũ": f"{c.old_b_mm}×{c.old_h_mm}",
                "Tiết diện mới": f"{c.new_b_mm}×{c.new_h_mm}",
                "Lý do": c.reason,
            }
            for c in changes
        ],
    }


def apply_btct_one_click_optimization(info: ProjectInfo, opt_bundle: Dict[str, Any]) -> Dict[str, int]:
    """Áp dụng trực tiếp kế hoạch tối ưu 1 chạm vào ProjectInfo BTCT."""
    plan = opt_bundle.get("plan")
    if not isinstance(plan, SectionUpsizePlan) or not plan.has_changes:
        return {"columns": 0, "beams": 0, "columns_updated": 0, "beams_updated": 0}
    raw = apply_section_upsize_plan(info, plan) or {}
    cols = int(raw.get("columns_updated", raw.get("columns", 0)) or 0)
    beams = int(raw.get("beams_updated", raw.get("beams", 0)) or 0)
    return {
        **raw,
        "columns": cols,
        "beams": beams,
        "columns_updated": cols,
        "beams_updated": beams,
    }
