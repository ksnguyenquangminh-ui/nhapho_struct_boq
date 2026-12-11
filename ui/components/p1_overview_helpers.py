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
    # Đồng bộ thêm các cột vẽ thêm / cột cấy từ bản vẽ CAD đã chốt của từng tầng
    from core.geometry.column_cad_sync import (
        _get_story_active_bboxes,
        _resolve_custom_col_bbox,
        classify_column_continuity,
        evaluate_column_size_warning,
        get_story_custom_columns,
    )
    has_bm = bool(getattr(getattr(info, "basement", None), "enabled", False))
    rec_b = int(getattr(info.preliminary, "col_b_mm", 200) or 200)
    rec_h = int(getattr(info.preliminary, "col_h_mm", 300) or 300)
    s_indices = ([-1] if has_bm else []) + list(range(len(info.stories)))
    for si in s_indices:
        if not is_column_story_drawn(info, si):
            continue
        customs = get_story_custom_columns(info, si)
        if not customs:
            continue
        st_lbl = "Tầng hầm" if si == -1 else info.stories[si].name
        lower_bbs = _get_story_active_bboxes(info, si - 1) if (si > 0 or (si == 0 and has_bm)) else []
        for cc in customs:
            if not bool(cc.get("active", True)):
                continue
            bb = _resolve_custom_col_bbox(cc)
            ci = classify_column_continuity(bb, si, has_bm, lower_bbs, kind="custom")
            cb_i, ch_i = int(cc.get("b_mm", rec_b) or rec_b), int(cc.get("h_mm", rec_h) or rec_h)
            sw = evaluate_column_size_warning(cb_i, ch_i, rec_b, rec_h)
            st_txt_c = f"{sw['badge']} • {ci['continuity_label']}"
            rows.append(
                {
                    "Tầng / Đợt": st_lbl,
                    "Ký hiệu": str(cc.get("col_id") or "CT-1"),
                    "Vị trí": f"{ci['continuity_label']} ({bb['x_center_m']:.2f}, {bb['y_center_m']:.2f}m)",
                    "Đề xuất TCVN (mm)": f"{rec_b}×{rec_h}",
                    "Kích thước đã chọn (mm)": f"{cb_i}×{ch_i}",
                    "Đánh giá": st_txt_c,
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
    # Bổ sung các dầm phụ / dầm vẽ thêm trên CAD đã chốt nếu chưa có trong danh sách sơ bộ
    from core.geometry.beam_cad_sync import evaluate_beam_size_warning, recommend_beam_section_mm
    from models.project_model import get_story_slab_level_name
    existing_keys = {(str(r.get('Tầng', '')), str(r.get('Ký hiệu', ''))) for r in rows}
    for si, st_b in enumerate(info.stories):
        if not is_beam_story_drawn(info, si):
            continue
        st_tag = get_story_slab_level_name(info.stories, si)
        for bm in getattr(st_b, 'beams', None) or []:
            if not bm.active or not bm.is_secondary:
                continue
            if (st_tag, str(bm.label)) in existing_keys or any(str(bm.label) in k[1] and k[0] == st_tag for k in existing_keys):
                continue
            rb, rh = recommend_beam_section_mm(info, bm.length_m, is_secondary=True)
            sw = evaluate_beam_size_warning(int(bm.b_mm), int(bm.h_mm), rb, rh, length_m=bm.length_m, is_secondary=True)
            rows.append(
                {
                    'Tầng': st_tag,
                    'Ký hiệu': str(bm.label),
                    'Loại dầm': f'{bm.beam_type} (CAD)',
                    'Vị trí / Nhịp': f'({bm.x1_m:.2f},{bm.y1_m:.2f})→({bm.x2_m:.2f},{bm.y2_m:.2f}) L={bm.length_m:.2f}m',
                    'Đề xuất TCVN (mm)': f'{rb}×{rh}',
                    'Kích thước đã chọn (mm)': f'{int(bm.b_mm)}×{int(bm.h_mm)}',
                    'Đánh giá': sw['badge'],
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
    # Đồng bộ bổ sung các ô Sàn Tầng 1 (cốt ±0.000) khi đã xác nhận/chốt riêng ở Tab 3. Sàn
    if isinstance(getattr(info, 'slab_draw_confirmed', None), dict) and bool(info.slab_draw_confirmed.get('-1', False)):
        existing_t1 = any(str(r.get('Tầng', '')).strip() in ('Tầng 1', 'Sàn Tầng 1') for r in rows)
        if not existing_t1:
            from core.geometry.slab_cad_sync import build_story_slab_cad_payload
            g_pl = build_story_slab_cad_payload(info, -1, 'Sàn Tầng 1', [], draft, locked=True)
            for gp in g_pl['panels']:
                if not gp['active']:
                    continue
                st_g = '⚠️ < Sơ bộ' if gp['is_smaller_than_prelim'] else '✅ Đạt SB'
                rows.append(
                    {
                        'Tầng': 'Sàn Tầng 1',
                        'Ký hiệu': str(gp['panel_tag']),
                        'Loại ô': f"{gp['mode']} • {gp['func_label']}",
                        'Kích thước / Vị trí': f"Ô {gp['bay_key']} ({gp['lx_m']:.2f}×{gp['ly_m']:.2f}m)",
                        'Đề xuất h (mm)': int(gp['rec_h_mm']),
                        'Bề dày đã chọn (mm)': int(gp['h_mm']),
                        'Đánh giá': st_g,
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


def evaluate_overview_apply_readiness(
    info: ProjectInfo,
    all_detailed: List[Any],
    draft: Optional[Dict[str, Tuple[int, int]]] = None,
) -> Dict[str, Any]:
    """
    Đánh giá điều kiện Áp dụng toàn bộ cấu kiện ở Tab 6 (Sơ bộ toàn nhà) theo đúng
    những cấu kiện thực sự đã vẽ / đã đề xuất trong Bảng sơ bộ toàn nhà:
    - Bắt buộc có ít nhất 1 Cột đã vẽ, 1 Dầm đã vẽ và 1 Ô sàn đã vẽ để đảm bảo mô hình Bước 2 hợp lệ.
    - Trả về đúng danh sách cấu kiện áp dụng (`drawn_els`) và tổng số dòng hiển thị (`total_overview_count`).
    """
    drawn = filter_drawn_prelim_elements(info, all_detailed)
    stat = get_drawn_summary_status(info)
    draft_map = draft or {}
    col_rows = build_overview_column_rows(info, drawn["col"], draft_map)
    beam_rows = build_overview_beam_rows(info, drawn["beam"], draft_map)
    slab_rows = build_overview_slab_rows(info, drawn["slab"], draft_map)
    stair_rows = build_overview_stair_rows(info)
    fnd_rows = build_overview_foundation_rows(info)
    sub_rows, sub_meta = build_overview_substructure_beam_rows(info)

    blocking_reasons: List[str] = []
    if not drawn["col"]:
        blocking_reasons.append("Tab 1. Cột (chưa xác nhận vẽ cột nào)")
    if not drawn["beam"]:
        blocking_reasons.append("Tab 2. Dầm (chưa xác nhận vẽ dầm nào)")
    if not drawn["slab"]:
        blocking_reasons.append("Tab 3. Sàn (chưa xác nhận vẽ ô sàn nào)")

    total_overview_count = (
        len(col_rows)
        + len(beam_rows)
        + len(slab_rows)
        + len(stair_rows)
        + len(fnd_rows)
        + len(sub_rows)
    )
    return {
        "can_apply": len(blocking_reasons) == 0,
        "blocking_reasons": blocking_reasons,
        "drawn": drawn,
        "drawn_els": drawn["all"],
        "stat": stat,
        "col_rows": col_rows,
        "beam_rows": beam_rows,
        "slab_rows": slab_rows,
        "stair_rows": stair_rows,
        "fnd_rows": fnd_rows,
        "sub_rows": sub_rows,
        "sub_meta": sub_meta,
        "total_overview_count": total_overview_count,
    }


def _sync_confirmed_foundation_layout_to_prelim_dims(
    info: ProjectInfo,
    draft: Optional[Dict[str, Tuple[int, int]]] = None,
) -> None:
    """Đồng bộ kích thước Móng đã xác nhận trong foundation_layout (Tab 5) sang info.foundation_prelim_dims & draft."""
    if not is_foundation_prelim_suggested(info):
        return
    soil = getattr(info, "soil", None)
    lay = getattr(soil, "foundation_layout", None) if soil is not None else None
    if not isinstance(lay, dict):
        return
    ft = str(getattr(soil, "foundation_type", "Móng đơn") or "Móng đơn")
    from models.project_model import make_foundation_id

    if ft == "Móng băng":
        for stp in lay.get("strips", []):
            if not bool(stp.get("active", True)):
                continue
            ax_lbl = str(stp.get("axis_label", "") or "")
            if not ax_lbl:
                continue
            f_id = make_foundation_id(ft, ax_lbl)
            b_mm = max(600, int(round(float(stp.get("width_m", 1.2) or 1.2) * 1000.0)))
            h_mm = max(300, int(round(float(stp.get("h_m", 0.5) or 0.5) * 1000.0)))
            info.foundation_prelim_dims[f_id] = [b_mm, h_mm]
            if draft is not None and f"FND:{f_id}" in draft:
                draft[f"FND:{f_id}"] = (b_mm, h_mm)
    else:
        is_pile = ft == "Móng cọc ép"
        for it in lay.get("items", []):
            if not bool(it.get("active", True)):
                continue
            ax = str(it.get("axis", "") or "")
            if not ax or it.get("is_custom", False):
                continue
            f_id = make_foundation_id(ft, ax)
            if is_pile:
                val_b = max(1, int(it.get("n_piles", 2) or 2))
                val_h = max(400, int(round(float(it.get("h_m", 0.7) or 0.7) * 1000.0)))
            else:
                val_b = max(500, int(round(float(it.get("b_m", 1.2) or 1.2) * 1000.0)))
                val_h = max(500, int(round(float(it.get("l_m", 1.4) or 1.4) * 1000.0)))
            info.foundation_prelim_dims[f_id] = [val_b, val_h]
            if draft is not None and f"FND:{f_id}" in draft:
                draft[f"FND:{f_id}"] = (val_b, val_h)


def apply_overview_drawn_elements_to_project(
    info: ProjectInfo,
    draft: Dict[str, Tuple[int, int]],
    prelim_report: Any,
) -> Dict[str, Any]:
    """
    Áp dụng DUY NHẤT các cấu kiện đã có trong Bảng sơ bộ toàn nhà vào ProjectInfo và đồng bộ trạng thái
    tắt các tầng/cấu kiện chưa vẽ để Bước 2 (Tải trọng) nhận 100% cùng một mô hình thống nhất:
    1. Chỉ ghi kích thước từ `draft` cho tập cấu kiện đã vẽ (`drawn_els`).
    2. Đồng bộ kích thước móng đã xác nhận ở Tab 5 (`foundation_layout`) vào `info.foundation_prelim_dims`.
    3. Tắt các cột, dầm, ô sàn & ban công thuộc những tầng chưa xác nhận vẽ để Bước 2 không đọc nhầm cấu kiện mặc định.
    """
    from core.design.preliminary_sizing import apply_detailed_preliminary_to_project

    all_detailed = list(getattr(prelim_report, "detailed_elements", None) or [])
    readiness = evaluate_overview_apply_readiness(info, all_detailed, draft)
    if not readiness["can_apply"]:
        raise ValueError("Chưa đủ cấu kiện bắt buộc để áp dụng: " + ", ".join(readiness["blocking_reasons"]))

    drawn_els = readiness["drawn_els"]
    drawn_selections: Dict[str, Tuple[int, int]] = {}
    for el in drawn_els:
        if el.uid in draft:
            drawn_selections[el.uid] = (int(draft[el.uid][0]), int(draft[el.uid][1]))
        else:
            drawn_selections[el.uid] = (int(el.cur_b_mm), int(el.cur_h_mm))

    updated_cfg = apply_detailed_preliminary_to_project(info, drawn_selections, prelim_report)

    # Giữ ưu tiên kích thước móng đã xác nhận trực tiếp ở Tab 5 (foundation_layout)
    _sync_confirmed_foundation_layout_to_prelim_dims(info, draft=draft)

    # Đồng bộ trạng thái chưa vẽ vào mô hình để Bước 2 không đọc cấu kiện chưa tạo
    for s_idx, st_cfg in enumerate(info.stories):
        if not is_column_story_drawn(info, s_idx):
            cmap_s = info.get_story_column_layout(s_idx)
            for rec in cmap_s.values():
                if isinstance(rec, dict):
                    rec["active"] = False
            st_cfg.column_layout = cmap_s
        if not is_beam_story_drawn(info, s_idx):
            for bm in getattr(st_cfg, "beams", []) or []:
                bm.active = False
        if not is_slab_story_drawn(info, s_idx):
            for bk in list((getattr(st_cfg, "bay_modes", None) or {}).keys()):
                st_cfg.bay_modes[bk] = "Trống"
            st_cfg.front_cantilever_m = 0.0
            st_cfg.rear_cantilever_m = 0.0
            st_cfg.left_cantilever_m = 0.0
            st_cfg.right_cantilever_m = 0.0
            if hasattr(st_cfg, "slab_openings"):
                st_cfg.slab_openings = []

    applied_snapshot = {
        el.uid: (
            int(draft[el.uid][0]) if el.uid in draft else int(el.cur_b_mm),
            int(draft[el.uid][1]) if el.uid in draft else int(el.cur_h_mm),
        )
        for el in drawn_els
    }
    return {
        "updated_cfg": updated_cfg,
        "drawn_els": drawn_els,
        "applied_snapshot": applied_snapshot,
        "readiness": readiness,
    }


def render_full_model_audit_panel(info: Any, layers: Any, ver: int) -> None:
    """Hiển thị Bảng Kiểm toán Toàn mô hình 7 nhóm (Bước 1 → Bước 2 → Sẵn sàng FEM Bước 3) tại Tab 7."""
    import pandas as pd
    import streamlit as st
    from core.geometry.full_model_auditor import audit_full_structural_model

    aud = audit_full_structural_model(info, finishing_layers=layers)
    n_err = int(aud["error_count"])
    n_warn = int(aud["warning_count"])
    fem_adv = str(aud["fem_mode_advice"])
    hdr = (
        f"🩺 Kiểm toán Toàn mô hình 7 nhóm (Cột–Dầm–Sàn–Tường–Thang–Ngầm–Truyền tải): "
        + (f"🚨 {n_err} lỗi đỏ • {n_warn} lưu ý" if n_err > 0 else f"✅ 0 lỗi đỏ • {n_warn} lưu ý")
        + (" • 🧭 Khuyến nghị FEM 3D" if fem_adv == "3D_RECOMMENDED" else " • ✅ Đạt chuẩn FEM 2D/3D")
    )
    with st.expander(hdr, expanded=(n_err > 0)):
        c1, c2, c3, c4 = st.columns(4, gap="small")
        c1.metric("Trạng thái Bước 1–2", "Đạt chuẩn" if aud["ready_for_step2"] else f"{n_err} lỗi đỏ")
        c2.metric("Tổng lực truyền về T1", f"{aud['load_transfer']['total_t1_des_kN']:.1f} kN")
        c3.metric("Giằng móng / Đà kiềng", f"{aud['substructure']['active_tie_beams']} / {aud['substructure']['active_plinth_beams']}")
        c4.metric("Nguồn nội lực đề xuất", "FEM 3D (6 DOF)" if fem_adv == "3D_RECOMMENDED" else "FEM 2D / 3D")

        for e_txt in aud["errors"][:8]:
            st.error(e_txt)
        for w_txt in aud["warnings"][:8]:
            st.warning(w_txt)
        if aud["fem3d_reasons"]:
            st.info("🧭 **Lý do khuyến nghị FEM 3D (6 DOF):** " + " • ".join(aud["fem3d_reasons"][:5]))
        if aud["fem3d_modeling_gaps"]:
            st.caption("🔬 **Lưu ý Bước 3:** " + " ".join(aud["fem3d_modeling_gaps"]))

        st_rows = [
            {
                "Tầng": s["story_name"],
                "Dầm hoạt động": s["active_beams"],
                "Dầm phụ/Console": s["secondary_beams"],
                "Tường dầm": s["active_walls"],
                "Vách sàn": s.get("partition_walls", 0),
                "Tường mồ côi": s["orphan_walls"],
                "Lỗi đỏ": s["check_errors"],
                "Lưu ý": s["check_warnings"],
            }
            for s in aud["story_summaries"]
        ]
        if st_rows:
            st.dataframe(pd.DataFrame(st_rows), width="stretch", hide_index=True)
        st.caption(f"🪜 **Cầu thang:** {aud['stair']['note']} • **H_cổ móng:** {aud['substructure']['neck_h_m']:.2f} m.")
