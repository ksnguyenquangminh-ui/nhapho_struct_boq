"""
ui/components/p1_overview_helpers.py
Lõi tổng hợp dữ liệu CHỈ ĐỌC cho Tab 6 (Sơ bộ toàn nhà):
- Chỉ tổng hợp đúng các cấu kiện đã được vẽ / xác nhận từ 5 tab trước (Cột, Dầm, Sàn, Cầu thang, Phần ngầm).
- Tuyệt đối không tự sinh cấu kiện ở các tầng/nhóm chưa vẽ.
- Phần Móng đọc trực tiếp từ info.soil.foundation_layout (chỉ khi đã bấm 'Đề xuất sơ bộ theo số tầng')
  và tự động phản ánh mọi thay đổi sau khi người dùng nhấn 'Xác nhận thay đổi móng'.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from models.project_model import ProjectInfo, get_story_slab_level_name, make_story_tag
from models.substructure_model import (
    get_or_sync_substructure_config,
    resolve_substructure_beams,
    sync_foundation_depth_with_neck,
)
from ui.ui_helpers import evaluate_size_status


def is_foundation_prelim_suggested(info: ProjectInfo) -> bool:
    """Kiểm tra người dùng đã nhấn nút 'Đề xuất sơ bộ theo số tầng' cho loại móng hiện hành hay chưa."""
    soil = getattr(info, "soil", None)
    if soil is None:
        return False
    lay = getattr(soil, "foundation_layout", None)
    if not isinstance(lay, dict):
        return False
    return (
        bool(lay.get("prelim_suggested", False))
        and str(lay.get("prelim_suggested_ftype", "")) == str(getattr(soil, "foundation_type", ""))
    )


def is_column_story_drawn(info: ProjectInfo, story_index: int) -> bool:
    """Kiểm tra đợt cột story_index (-1: hầm, 0..N-1: tầng thân) đã được xác nhận vẽ ở Tab 1. Cột chưa."""
    return bool(info.is_column_draw_confirmed(int(story_index)))


def is_beam_story_drawn(info: ProjectInfo, story_index: int) -> bool:
    """Kiểm tra hệ dầm tầng story_index (0..N-1) đã được xác nhận vẽ ở Tab 2. Dầm chưa."""
    mp = getattr(info, "beam_draw_confirmed", None)
    if not isinstance(mp, dict):
        return False
    return bool(mp.get(str(int(story_index)), False))


def is_slab_story_drawn(info: ProjectInfo, story_index: int) -> bool:
    """Kiểm tra hệ sàn tầng story_index (-1: sàn nền T1, 0..N-1: sàn tầng trên) đã được xác nhận vẽ chưa."""
    mp = getattr(info, "slab_draw_confirmed", None)
    if not isinstance(mp, dict):
        return False
    if int(story_index) == -1:
        if bool(mp.get("-1", False)):
            return True
        return any(bool(v) for v in mp.values())
    return bool(mp.get(str(int(story_index)), False))


def _resolve_el_story_index(info: ProjectInfo, el: Any) -> int:
    """Trích chỉ số tầng (-1 cho hầm, 0..N-1 cho tầng thân) của DetailedPreliminaryElement."""
    raw_si = getattr(el, "story_index", None)
    if raw_si is not None:
        try:
            si = int(raw_si)
            if si == -1 or (0 <= si < len(info.stories)):
                return si
        except (TypeError, ValueError):
            raw_si = None
    tag = str(getattr(el, "story_tag", "") or "")
    el_id = str(getattr(el, "element_id", "") or "")
    if tag == "HM" or el_id.startswith("CH-"):
        return -1
    for i, st_cfg in enumerate(info.stories):
        st_tag = make_story_tag(i)
        if tag in (st_tag, st_cfg.name, f"T{i + 1}") or el_id.endswith(f"-{st_tag}"):
            return i
    return 0


def filter_drawn_prelim_elements(
    info: ProjectInfo,
    all_detailed: List[Any],
) -> Dict[str, List[Any]]:
    """Lọc danh sách cấu kiện sơ bộ: chỉ giữ các cấu kiện thuộc tầng/nhóm thực sự đã vẽ."""
    drawn_cols: List[Any] = []
    drawn_beams: List[Any] = []
    drawn_slabs: List[Any] = []
    drawn_fnds: List[Any] = []
    fnd_ready = is_foundation_prelim_suggested(info)

    for el in all_detailed:
        cat = str(getattr(el, "category", "") or "")
        if cat == "Cột":
            if is_column_story_drawn(info, _resolve_el_story_index(info, el)):
                drawn_cols.append(el)
        elif cat == "Dầm":
            if is_beam_story_drawn(info, _resolve_el_story_index(info, el)):
                drawn_beams.append(el)
        elif cat == "Sàn & Ban công":
            if is_slab_story_drawn(info, _resolve_el_story_index(info, el)):
                drawn_slabs.append(el)
        elif cat == "Móng":
            if fnd_ready:
                drawn_fnds.append(el)

    return {
        "col": drawn_cols,
        "beam": drawn_beams,
        "slab": drawn_slabs,
        "fnd": drawn_fnds,
        "all": drawn_cols + drawn_beams + drawn_slabs + drawn_fnds,
    }


def get_drawn_summary_status(info: ProjectInfo) -> Dict[str, Any]:
    """Thống kê số tầng đã xác nhận vẽ của từng tab để Tab 6 hiển thị rõ hạng mục nào chưa vẽ."""
    n_st = len(info.stories)
    has_bm = bool(getattr(getattr(info, "basement", None), "enabled", False))
    col_indices = ([-1] if has_bm else []) + list(range(n_st))
    col_drawn = [i for i in col_indices if is_column_story_drawn(info, i)]
    beam_drawn = [i for i in range(n_st) if is_beam_story_drawn(info, i)]
    slab_drawn = [i for i in range(n_st) if is_slab_story_drawn(info, i)]
    stair_on = bool(getattr(getattr(info, "stairwell", None), "enabled", False))
    elev_on = bool(getattr(getattr(info, "elevator", None), "enabled", False))
    fnd_ready = is_foundation_prelim_suggested(info)

    missing_labels: List[str] = []
    if not col_drawn:
        missing_labels.append("1. Cột (chưa vẽ đợt cột nào)")
    elif len(col_drawn) < len(col_indices):
        missing_labels.append(f"1. Cột (mới vẽ {len(col_drawn)}/{len(col_indices)} đợt)")
    if not beam_drawn:
        missing_labels.append("2. Dầm (chưa vẽ tầng nào)")
    elif len(beam_drawn) < n_st:
        missing_labels.append(f"2. Dầm (mới vẽ {len(beam_drawn)}/{n_st} tầng)")
    if not slab_drawn:
        missing_labels.append("3. Sàn (chưa vẽ tầng nào)")
    elif len(slab_drawn) < n_st:
        missing_labels.append(f"3. Sàn (mới vẽ {len(slab_drawn)}/{n_st} tầng)")
    if not fnd_ready:
        missing_labels.append("5. Phần ngầm (chưa nhấn Đề xuất sơ bộ theo số tầng)")

    return {
        "col_drawn": col_drawn,
        "col_total": len(col_indices),
        "beam_drawn": beam_drawn,
        "beam_total": n_st,
        "slab_drawn": slab_drawn,
        "slab_total": n_st,
        "stair_enabled": stair_on,
        "elevator_enabled": elev_on,
        "fnd_suggested": fnd_ready,
        "has_any_drawn": bool(col_drawn or beam_drawn or slab_drawn or stair_on or elev_on or fnd_ready),
        "missing_labels": missing_labels,
    }


def build_overview_column_rows(
    info: ProjectInfo,
    drawn_col_els: List[Any],
    draft: Dict[str, Tuple[int, int]],
) -> List[Dict[str, Any]]:
    """Tạo bảng tổng hợp CHỈ ĐỌC cho các Cột đã vẽ."""
    rows: List[Dict[str, Any]] = []
    for el in drawn_col_els:
        ch_b, ch_h = draft.get(el.uid, (int(el.cur_b_mm), int(el.cur_h_mm)))
        st_txt = evaluate_size_status(ch_b, ch_h, int(el.rec_b_mm), int(el.rec_h_mm), mode="section")
        rows.append(
            {
                "Tầng / Đợt": str(el.story_tag),
                "Ký hiệu": str(el.element_id),
                "Vị trí": str(el.location_desc),
                "Đề xuất TCVN (mm)": f"{int(el.rec_b_mm)}×{int(el.rec_h_mm)}",
                "Kích thước đã chọn (mm)": f"{int(ch_b)}×{int(ch_h)}",
                "Đánh giá": st_txt,
            }
        )
    return rows


def build_overview_beam_rows(
    info: ProjectInfo,
    drawn_beam_els: List[Any],
    draft: Dict[str, Tuple[int, int]],
) -> List[Dict[str, Any]]:
    """Tạo bảng tổng hợp CHỈ ĐỌC cho các Dầm đã vẽ."""
    rows: List[Dict[str, Any]] = []
    for el in drawn_beam_els:
        ch_b, ch_h = draft.get(el.uid, (int(el.cur_b_mm), int(el.cur_h_mm)))
        st_txt = evaluate_size_status(ch_b, ch_h, int(el.rec_b_mm), int(el.rec_h_mm), mode="section")
        rows.append(
            {
                "Tầng": str(el.story_tag),
                "Ký hiệu": str(el.element_id),
                "Loại dầm": str(el.sub_type),
                "Vị trí / Nhịp": str(el.location_desc),
                "Đề xuất TCVN (mm)": f"{int(el.rec_b_mm)}×{int(el.rec_h_mm)}",
                "Kích thước đã chọn (mm)": f"{int(ch_b)}×{int(ch_h)}",
                "Đánh giá": st_txt,
            }
        )
    return rows


def build_overview_slab_rows(
    info: ProjectInfo,
    drawn_slab_els: List[Any],
    draft: Dict[str, Tuple[int, int]],
) -> List[Dict[str, Any]]:
    """Tạo bảng tổng hợp CHỈ ĐỌC cho các Ô sàn & Ban công đã vẽ."""
    rows: List[Dict[str, Any]] = []
    for el in drawn_slab_els:
        _, ch_h = draft.get(el.uid, (0, int(el.cur_h_mm)))
        st_txt = evaluate_size_status(0, ch_h, 0, int(el.rec_h_mm), mode="slab")
        rows.append(
            {
                "Tầng": str(el.story_tag),
                "Ký hiệu": str(el.element_id),
                "Loại ô": str(el.sub_type),
                "Kích thước / Vị trí": str(el.location_desc),
                "Đề xuất h (mm)": int(el.rec_h_mm),
                "Bề dày đã chọn (mm)": int(ch_h),
                "Đánh giá": st_txt,
            }
        )
    return rows


def build_overview_stair_rows(info: ProjectInfo) -> List[Dict[str, Any]]:
    """Tạo bảng tổng hợp CHỈ ĐỌC cho Cầu thang bộ & Thang máy (nếu đang bật)."""
    rows: List[Dict[str, Any]] = []
    sw = getattr(info, "stairwell", None)
    if sw is not None and bool(getattr(sw, "enabled", False)):
        s_lo = max(0, min(int(getattr(sw, "start_story_index", 0) or 0), max(0, len(info.stories) - 1)))
        s_hi = max(s_lo, min(int(getattr(sw, "end_story_index", max(0, len(info.stories) - 1)) or 0), max(0, len(info.stories) - 1)))
        lo_nm = info.stories[s_lo].name if info.stories else "Tầng 1"
        hi_nm = get_story_slab_level_name(info.stories, s_hi) if info.stories else "Tầng Mái"
        rows.append(
            {
                "Hạng mục": "Cầu thang bộ BTCT",
                "Kiểu / Thông số": str(getattr(sw, "stair_type_code", "2_ve_chu_U")),
                "Vị trí": f"Ô ({int(sw.bay_ix)}, {int(sw.bay_iy)}) • Phương {sw.span_direction}",
                "Phạm vi tầng": f"{lo_nm} → {hi_nm}",
                "Kích thước đã chọn": f"Bản dày {int(sw.waist_mm)} mm • Vế {float(sw.flight_width_m):.2f} m • {int(sw.num_steps)} bậc",
            }
        )
    ev = getattr(info, "elevator", None)
    if ev is not None and bool(getattr(ev, "enabled", False)):
        rows.append(
            {
                "Hạng mục": "Thang máy gia đình",
                "Kiểu / Thông số": f"{int(getattr(ev, 'capacity_kg', 450) or 450)} kg ({getattr(ev, 'shaft_type', 'khung_btct')})",
                "Vị trí": f"Hố PIT sâu -{float(getattr(ev, 'pit_depth_m', 1.4) or 1.4):.2f} m",
                "Phạm vi tầng": f"{len(info.stories)} tầng",
                "Kích thước đã chọn": f"Giếng {float(ev.shaft_w_m):.2f}×{float(ev.shaft_l_m):.2f} m",
            }
        )
    return rows


_POS_OV_LABELS = {
    "auto": "Tự động",
    "corner": "Móng góc",
    "edge": "Móng biên",
    "inner": "Móng giữa",
    "edge_flip": "Biên đảo chiều",
}


def build_overview_foundation_rows(info: ProjectInfo) -> List[Dict[str, Any]]:
    """
    Tổng hợp CHỈ ĐỌC danh sách Móng trực tiếp từ info.soil.foundation_layout:
    - Trả về [] nếu chưa nhấn 'Đề xuất sơ bộ theo số tầng'.
    - Khi đã đề xuất và người dùng chỉnh sửa + bấm 'Xác nhận thay đổi móng' ở Tab 5,
      bảng này tự động cập nhật tức thì đúng kích thước, số cọc, vị trí và lệch tâm mới nhất.
    """
    if not is_foundation_prelim_suggested(info):
        return []

    soil = getattr(info, "soil", None)
    lay = getattr(soil, "foundation_layout", None) if soil is not None else None
    if not isinstance(lay, dict):
        return []

    ft = str(getattr(soil, "foundation_type", "Móng đơn") or "Móng đơn")
    is_pile = ft == "Móng cọc ép"
    is_strip = ft == "Móng băng"
    has_bm = bool(getattr(getattr(info, "basement", None), "enabled", False))
    base_sidx = -1 if has_bm else 0

    rows: List[Dict[str, Any]] = []
    if is_strip:
        for stp in lay.get("strips", []):
            if not bool(stp.get("active", True)):
                continue
            pos_ov = str(stp.get("position_override", "auto") or "auto")
            rows.append(
                {
                    "Ký hiệu": str(stp.get("code", "MB")),
                    "Trục": f"{stp.get('axis_label', '')} (Phương {stp.get('axis_dir', 'Y')})",
                    "Vị trí": _POS_OV_LABELS.get(pos_ov, "Tự động"),
                    "Bề rộng B (m)": round(float(stp.get("width_m", 1.2) or 1.2), 2),
                    "Dầm móng (m)": round(float(stp.get("beam_w_m", 0.30) or 0.30), 2),
                    "Lệch tâm e (m)": round(float(stp.get("ecc_m", 0.0) or 0.0), 3),
                }
            )
    else:
        for it in lay.get("items", []):
            if not bool(it.get("active", True)):
                continue
            ax = str(it.get("axis", "") or "")
            if ax and not it.get("is_custom", False) and hasattr(info, "is_column_active") and not info.is_column_active(ax, story_index=base_sidx):
                continue
            pos_ov = str(it.get("position_override", "auto") or "auto")
            role_disp = _POS_OV_LABELS[pos_ov] if pos_ov != "auto" else str(it.get("col_role", "Tự động") or "Tự động")
            row_d: Dict[str, Any] = {
                "Ký hiệu": str(it.get("code", "M1")),
                "Trục": ax,
                "Vị trí": role_disp,
                "Hướng": str(it.get("orientation", "Phương X")),
            }
            if is_pile:
                row_d["Số cọc"] = int(it.get("n_piles", 2) or 2)
                row_d["Đài B×L×H (m)"] = (
                    f"{float(it.get('b_m', 1.2)):.2f}×{float(it.get('l_m', 1.2)):.2f}×{float(it.get('h_m', 0.7)):.2f}"
                )
            else:
                row_d["Đế B×L×H (m)"] = (
                    f"{float(it.get('b_m', 1.2)):.2f}×{float(it.get('l_m', 1.4)):.2f}×{float(it.get('h_m', 0.5)):.2f}"
                )
            row_d["Lệch tâm (ex, ey)"] = (
                f"({float(it.get('ecc_x_m', 0.0)):+.2f}, {float(it.get('ecc_y_m', 0.0)):+.2f})"
            )
            rows.append(row_d)
    return rows


def build_overview_substructure_beam_rows(info: ProjectInfo) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Tổng hợp CHỈ ĐỌC Giằng móng & Đà kiềng (chỉ trả về khi Phần ngầm đã được đề xuất sơ bộ)."""
    neck_h = sync_foundation_depth_with_neck(info)
    cfg = get_or_sync_substructure_config(info)
    resolved = resolve_substructure_beams(cfg, neck_column_height_m=neck_h)
    meta = {
        "n_gm": len(resolved.active_tie_beams),
        "n_dk": len(resolved.active_plinth_beams),
        "suppressed": len(resolved.suppressed_plinth_beams),
        "z_tie_m": float(resolved.z_tie_m),
        "z_plinth_m": float(resolved.z_plinth_m),
    }
    if not is_foundation_prelim_suggested(info):
        meta["n_gm"] = 0
        meta["n_dk"] = 0
        return [], meta

    rows: List[Dict[str, Any]] = []
    for tb in resolved.active_tie_beams:
        rows.append(
            {
                "Tên": tb.name,
                "Loại": "Giằng móng",
                "Nhịp / Trục": f"{tb.node_start}–{tb.node_end} (Trục {tb.axis_line}, phương {tb.axis_dir})",
                "Dài L (m)": round(float(tb.length_m), 2),
                "Tiết diện (mm)": f"{int(tb.b_mm)}×{int(tb.h_mm)}",
                "Cao độ Z (m)": f"{float(resolved.z_tie_m):+.2f}",
            }
        )
    for pb in resolved.active_plinth_beams:
        is_edge = abs(float(getattr(pb, "dx_off_m", 0.0) or 0.0)) > 1e-5 or abs(float(getattr(pb, "dy_off_m", 0.0) or 0.0)) > 1e-5
        rows.append(
            {
                "Tên": pb.name,
                "Loại": "Đà kiềng (Biên)" if is_edge else "Đà kiềng (Giữa)",
                "Nhịp / Trục": f"{pb.node_start}–{pb.node_end} (Trục {pb.axis_line}, phương {pb.axis_dir})",
                "Dài L (m)": round(float(pb.length_m), 2),
                "Tiết diện (mm)": f"{int(pb.b_mm)}×{int(pb.h_mm)}",
                "Cao độ Z (m)": f"{float(resolved.z_plinth_m):+.2f}",
            }
        )
    return rows, meta
