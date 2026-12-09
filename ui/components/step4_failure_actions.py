"""Xử lý nâng cấp tiết diện cấu kiện không đạt, đồng bộ bản nháp Bước 1 và panel giao diện Bước 4."""

import re
from typing import Any, Dict, List, Optional, Tuple
import streamlit as st
from core.design.preliminary_sizing import calc_preliminary_sizing
from core.loads.dead_live_load import get_default_finishing_layers
from core.geotech_soil import calc_bearing_from_geotech, calc_pile_capacity_spt
from models.project_model import ProjectInfo, make_beam_full_id, make_column_axis_id, make_column_full_id
from models.result_model import ProjectResults
from ui.ui_helpers import render_action_button_marker


def apply_failed_size_upgrades(
    info: ProjectInfo,
    failed_items: List[Dict[str, Any]],
    selected_map: Dict[str, str],
) -> List[str]:
    """
    Điền trực tiếp các kích thước người dùng đã chọn vào Thông số đầu vào Bước 1 (ProjectInfo).
    Trả về danh sách mô tả các thay đổi đã áp dụng.
    """
    from ui.components.step4_failure_advisor import _KEEP_LABEL, _resolve_story_index, _set_bay_thickness_on_story
    applied_logs: List[str] = []
    if any(not st.beams for st in info.stories):
        info.ensure_story_layouts()

    # Ánh xạ panel_id -> bay_key của Bước 1 để cập nhật chính xác từng ô sàn
    slab_bay_lookup: Dict[Tuple[str, str], Tuple[int, str]] = {}
    for s_idx, story in enumerate(info.stories):
        main_cnt, roof_cnt = 0, 0
        for ix in range(len(info.grid.x_spans_m)):
            for iy in range(len(info.grid.y_spans_m)):
                mode = info.get_bay_mode(story, ix, iy)
                sw_full_here = (
                    info.is_stairwell_on_story(s_idx)
                    and bool(info.stairwell.full_bay)
                    and info.stairwell.bay_ix == ix
                    and info.stairwell.bay_iy == iy
                )
                if mode in ("Trống", "Cầu thang") or sw_full_here:
                    continue
                if mode == "Sân thượng":
                    roof_cnt += 1
                    base_pid = f"ST{roof_cnt}"
                else:
                    main_cnt += 1
                    base_pid = f"S{main_cnt}"
                slab_bay_lookup[(story.name, base_pid)] = (s_idx, f"{ix}-{iy}")
        if story.front_cantilever_m > 0:
            slab_bay_lookup[(story.name, "BC-Truoc")] = (s_idx, "BC-FRONT")
        if story.rear_cantilever_m > 0:
            slab_bay_lookup[(story.name, "BC-Sau")] = (s_idx, "BC-REAR")
        if float(getattr(story, "left_cantilever_m", 0.0) or 0.0) > 0:
            slab_bay_lookup[(story.name, "BC-Trai")] = (s_idx, "BC-LEFT")
            slab_bay_lookup[(story.name, "BC-Trái")] = (s_idx, "BC-LEFT")
        if float(getattr(story, "right_cantilever_m", 0.0) or 0.0) > 0:
            slab_bay_lookup[(story.name, "BC-Phai")] = (s_idx, "BC-RIGHT")
            slab_bay_lookup[(story.name, "BC-Phải")] = (s_idx, "BC-RIGHT")
        if float(getattr(story, "left_cantilever_m", 0.0) or 0.0) > 0:
            slab_bay_lookup[(story.name, "BC-Trai")] = (s_idx, "BC-LEFT")
            slab_bay_lookup[(story.name, "BC-Trái")] = (s_idx, "BC-LEFT")
        if float(getattr(story, "right_cantilever_m", 0.0) or 0.0) > 0:
            slab_bay_lookup[(story.name, "BC-Phai")] = (s_idx, "BC-RIGHT")
            slab_bay_lookup[(story.name, "BC-Phải")] = (s_idx, "BC-RIGHT")

    for item in failed_items:
        uid = item["uid"]
        choice = str(selected_map.get(uid, _KEEP_LABEL) or _KEEP_LABEL).strip()
        if not choice or choice == _KEEP_LABEL:
            continue

        kind = item["kind"]
        meta = item["meta"]

        if kind == "slab":
            m = re.search(r"(\d+)", choice)
            if not m:
                continue
            new_h = int(m.group(1))
            st_name = meta["story_name"]
            pid = meta["panel_id"]
            base_pid = re.sub(r"-\d+$", "", pid)
            pid_up = pid.upper()
            if "TRUOC" in pid_up or "TRƯỚC" in pid_up or "FRONT" in pid_up:
                mapped = (_resolve_story_index(info, st_name), "BC-FRONT")
            elif "SAU" in pid_up or "REAR" in pid_up:
                mapped = (_resolve_story_index(info, st_name), "BC-REAR")
            elif "TRAI" in pid_up or "TRÁI" in pid_up or "LEFT" in pid_up:
                mapped = (_resolve_story_index(info, st_name), "BC-LEFT")
            elif "PHAI" in pid_up or "PHẢI" in pid_up or "RIGHT" in pid_up:
                mapped = (_resolve_story_index(info, st_name), "BC-RIGHT")
            else:
                mapped = slab_bay_lookup.get((st_name, pid)) or slab_bay_lookup.get((st_name, base_pid))
            if mapped is not None:
                s_idx, b_key = mapped
                _set_bay_thickness_on_story(info, s_idx, b_key, new_h)
            else:
                info.preliminary.slab_h_mm = max(int(info.preliminary.slab_h_mm), new_h)
            applied_logs.append(f"Sàn {item['element_id']} ({st_name}): {item['current_size']} → {choice}")

        elif kind == "beam":
            m = re.search(r"(\d+)\s*[×xX]\s*(\d+)", choice)
            if not m:
                continue
            new_b, new_h = int(m.group(1)), int(m.group(2))
            bid = meta["beam_id"]
            updated_bm = False
            for s_idx, story in enumerate(info.stories):
                for bm in story.beams:
                    if bm.active and make_beam_full_id(bm.label, s_idx) == bid:
                        bm.b_mm = new_b
                        bm.h_mm = new_h
                        updated_bm = True
                        break
                if updated_bm:
                    break
            if updated_bm:
                applied_logs.append(f"Dầm {bid}: {item['current_size']} → {choice}")

        elif kind == "column":
            m = re.search(r"(\d+)\s*[×xX]\s*(\d+)", choice)
            if not m:
                continue
            new_b, new_h = int(m.group(1)), int(m.group(2))
            cid = meta["col_id"]
            st_idx = _resolve_story_index(info, meta["story_name"])
            ax_lbl = str(meta.get("axis_label") or "").strip()
            if st_idx >= 0:
                story = info.stories[st_idx]
                if not ax_lbl:
                    for xl in info.grid.x_labels:
                        for yl in info.grid.y_labels:
                            if make_column_full_id(xl, yl, st_idx) == cid:
                                ax_lbl = make_column_axis_id(xl, yl)
                                break
                        if ax_lbl:
                            break
                if ax_lbl:
                    story.column_sections[ax_lbl] = (new_b, new_h)
                    # Đảm bảo nguyên tắc cấu tạo: cột các tầng dưới trên cùng trục >= cột tầng trên
                    for low_idx in range(st_idx):
                        low_st = info.stories[low_idx]
                        lb, lh = info.get_column_section_mm(low_st, ax_lbl)
                        if lb < new_b or lh < new_h:
                            low_st.column_sections[ax_lbl] = (max(lb, new_b), max(lh, new_h))
                    applied_logs.append(f"Cột {cid}: {item['current_size']} → {choice}")

        elif kind == "foundation":
            fid = meta["foundation_id"]
            if "Móng băng" in choice:
                info.soil.foundation_type = "Móng băng"
                applied_logs.append(f"Móng {fid}: Chuyển giải pháp sang Móng băng")
            elif "Móng cọc ép" in choice:
                info.soil.foundation_type = "Móng cọc ép"
                applied_logs.append(f"Móng {fid}: Chuyển giải pháp sang Móng cọc ép")
            elif "Df=" in choice:
                m_df = re.search(r"Df\s*=\s*([0-9.]+)", choice)
                if m_df:
                    info.soil.foundation_depth_m = float(m_df.group(1))
                    if getattr(info.soil, "soil_input_mode", "quick_tcvn") == "geotech_report" and info.soil.soil_layers:
                        bear = calc_bearing_from_geotech(info.soil.soil_layers, info.soil.foundation_depth_m)
                        info.soil.soil_bearing_R0_kPa = float(bear["R_kPa"])
                    applied_logs.append(f"Móng {fid}: Chiều sâu chôn móng Df → {info.soil.foundation_depth_m:.1f} m")
            elif "Lp=" in choice:
                m_sec = re.search(r"(\d+)\s*[×xX]\s*\d+", choice)
                m_lp = re.search(r"Lp\s*=\s*([0-9.]+)", choice)
                if m_sec:
                    info.soil.pile_section_mm = int(m_sec.group(1))
                if m_lp:
                    info.soil.pile_length_m = float(m_lp.group(1))
                if getattr(info.soil, "soil_input_mode", "quick_tcvn") == "geotech_report" and info.soil.soil_layers:
                    p_res = calc_pile_capacity_spt(
                        info.soil.soil_layers,
                        df_m=info.soil.foundation_depth_m,
                        pile_len_m=info.soil.pile_length_m,
                        pile_sec_mm=info.soil.pile_section_mm,
                        safety_factor=float(getattr(info.soil, "pile_safety_factor", 2.5)),
                        importance_class=info.importance_class,
                    )
                    info.soil.pile_capacity_kN = float(p_res["P_design_kN"])
                else:
                    # Quy đổi sức chịu tải ước tính tăng theo tiết diện / chiều dài cọc khi chọn nhanh
                    scale_p = (info.soil.pile_section_mm / 250.0) ** 1.4
                    new_ptk = round(max(float(info.soil.pile_capacity_kN) + 75.0, 350.0 * scale_p) / 25.0) * 25.0
                    info.soil.pile_capacity_kN = min(1200.0, float(new_ptk))
                    info.soil.quick_pile_capacity_kN = float(info.soil.pile_capacity_kN)
                applied_logs.append(
                    f"Móng cọc {fid}: Cọc {info.soil.pile_section_mm}×{info.soil.pile_section_mm}, "
                    f"Lp = {info.soil.pile_length_m:.0f} m (P_tk = {info.soil.pile_capacity_kN:.0f} kN)"
                )
            elif "số cọc lên" in choice:
                m_np = re.search(r"lên\s*(\d+)\s*cọc", choice)
                if m_np:
                    new_np = int(m_np.group(1))
                    prev = info.foundation_prelim_dims.get(fid)
                    cur_h_c = int(prev[1]) if (prev and len(prev) >= 2) else int(meta.get("cur_H_mm", 700))
                    info.foundation_prelim_dims[fid] = (new_np, cur_h_c)
                    applied_logs.append(f"Móng {fid}: Số cọc đài → {new_np} cọc (H = {cur_h_c} mm)")
            elif "H=" in choice:
                m_h = re.search(r"H\s*=\s*(\d+)", choice)
                if m_h:
                    new_h_cap = int(m_h.group(1))
                    prev = info.foundation_prelim_dims.get(fid)
                    prev_b = int(prev[0]) if (prev and len(prev) >= 2) else int(meta.get("cur_pile_count", 3))
                    info.foundation_prelim_dims[fid] = (prev_b, new_h_cap)
                    applied_logs.append(f"Móng {fid}: Chiều cao đài sơ bộ → H = {new_h_cap} mm")

        elif kind == "stair":
            m_w = re.search(r"Bản\s*(\d+)", choice)
            m_dcn = re.search(r"200[×xX](\d+)", choice)
            if m_w:
                info.stairwell.waist_mm = int(m_w.group(1))
            if m_dcn:
                info.stairwell.landing_beam_h_mm = int(m_dcn.group(1))
            applied_logs.append(f"Cầu thang: Bản {info.stairwell.waist_mm} mm | DCN 200×{info.stairwell.landing_beam_h_mm} mm")

    return applied_logs

STALE_RECALC_SENTINEL = "__STALE_NEED_RECALC__"

def invalidate_all_design_runs_for_recalc(session_state: Any, clear_p1_widgets: bool = True) -> None:
    """
    Đánh dấu toàn bộ dây chuyền Bước 2 (Tải trọng) → Bước 6 (Xuất hồ sơ) cần tính lại:
    - Xóa toàn bộ cache tải trọng & truyền tải Bước 2 và gỡ Bước 2 khỏi _visited_steps.
    - Gán sentinel STALE cho chữ ký Bước 3, 4, 5 để mọi nút chạy chuyển về MÀU ĐỎ và Bước 6 khóa xuất nháp cũ.
    """
    from ui.components.sidebar import STEPS

    # 1. Xóa cache Bước 1 (sơ bộ), Bước 2 (truyền tải / tải trọng), Bước 3 & Bước 6 (xuất hồ sơ)
    for k in (
        "_lt_cache_key",
        "_lt_cache_report",
        "_prelim_cache_key",
        "_prelim_cache_report",
        "_p6_export_cache_sig",
        "_p6_export_cache_bundle",
        "_p6_dl_done",
        "_p3_eq_cache_id",
        "boq_bbs_sync_info",
    ):
        session_state.pop(k, None)

    # Gỡ Bước 2 (Tải trọng) & Bước 5-6 khỏi danh sách đã hoàn tất để người dùng soát lại tải trọng mới
    visited = session_state.get("_visited_steps")
    if isinstance(visited, set):
        for st_idx in (1, 2, 3, 4, 5):
            if st_idx < len(STEPS):
                visited.discard(STEPS[st_idx])

    # 2. Đặt sentinel STALE cho chữ ký Bước 3, 4, 5 (không để None để p6_export nhận diện chuẩn)
    for sig_k in (
        "_p3_solved_sig",
        "p4_slab_sync_sig",
        "p4_beam_sync_sig",
        "p4_col_sync_sig",
        "p4_fnd_sync_sig",
        "boq_sync_sig",
    ):
        session_state[sig_k] = STALE_RECALC_SENTINEL

    # 3. Xóa cache khóa widget Tab 1 / Tab 2 nếu cần nạp giá trị mới từ info
    for k in list(session_state.keys()):
        if not isinstance(k, str):
            continue
        if k.startswith("_lt_cache") or k.startswith("_p2_cache") or k.startswith("p2_sync_sig"):
            session_state.pop(k, None)
        elif clear_p1_widgets and (
            k.startswith("soil_ftype_")
            or k.startswith("soil_df_")
            or k.startswith("pile_sec_")
            or k.startswith("pile_len_q_")
            or k.startswith("geo_pile_len_")
            or k.startswith("pile_cap_q_")
            or k.startswith("slab_input_editor_")
        ):
            session_state.pop(k, None)

def sync_upgrades_to_step1_draft(
    info: ProjectInfo,
    session_state: Any,
    failed_items: List[Dict[str, Any]],
    selected_map: Dict[str, str],
    foundation_type_changed: bool = False,
) -> Dict[str, Tuple[int, int]]:
    """
    Điền trực tiếp toàn bộ kích thước vừa nâng cấp từ Bước 4 vào bản nháp `prelim_draft_selections`
    của Tab Thông số đầu vào (Bước 1), giữ nguyên `prelim_applied_snapshot` cũ để nút
    '🔴 Có N thay đổi chưa lưu — Nhấn để Xác nhận Áp dụng lại' tự bật màu đỏ chờ người dùng xác nhận.
    """
    from ui.components.step4_failure_advisor import _KEEP_LABEL, _resolve_story_index
    k_ecc = float(session_state.get("prelim_k_ecc", 1.25))
    layers = session_state.get("slab_layers", get_default_finishing_layers())

    # Bảo toàn snapshot cũ (trước khi nâng cấp) để nút Áp dụng ở Bước 1 báo đỏ đúng số cấu kiện thay đổi
    old_draft = dict(session_state.get("prelim_draft_selections") or {})
    if session_state.get("prelim_applied_snapshot") is None and old_draft:
        session_state["prelim_applied_snapshot"] = {
            k: (int(v[0]), int(v[1])) for k, v in old_draft.items()
        }

    # Tính lại bảng chi tiết sơ bộ theo info vừa nâng cấp để lấy đúng el.cur_b_mm, el.cur_h_mm mới nhất
    prelim_rep = calc_preliminary_sizing(info, finishing_layers=layers, k_col_eccentricity=k_ecc)
    new_draft: Dict[str, Tuple[int, int]] = {}
    for el in prelim_rep.detailed_elements:
        if foundation_type_changed and el.category == "Móng":
            new_draft[el.uid] = (int(el.rec_b_mm), int(el.rec_h_mm))
        else:
            new_draft[el.uid] = (int(el.cur_b_mm), int(el.cur_h_mm))

    session_state["prelim_draft_selections"] = new_draft
    session_state["prelim_custom_applied"] = True
    session_state["last_prelim_k_ecc"] = k_ecc
    session_state["prelim_reset_rev"] = int(session_state.get("prelim_reset_rev", 0)) + 1
    session_state["layout_rev"] = int(session_state.get("layout_rev", 0)) + 1
    session_state["p1_sw_sync_rev"] = int(session_state.get("p1_sw_sync_rev", 0)) + 1

    # Nếu chỉ đổi thông số cầu thang hoặc chiều sâu/chiều dài cọc (không làm khác draft) -> buộc nút Áp dụng bật đỏ
    if session_state.get("prelim_applied_snapshot") == new_draft:
        session_state["prelim_applied_snapshot"] = None

    # Xác định sub-tab SỚM NHẤT bị thay đổi ở Bước 1 để người dùng xác nhận tuần tự không bỏ sót
    picked_items = [
        it for it in failed_items
        if str(selected_map.get(it["uid"], _KEEP_LABEL) or _KEEP_LABEL).strip() not in ("", _KEEP_LABEL)
    ]
    _kind_to_sub = {
        "column": "col",
        "col": "col",
        "beam": "beam",
        "slab": "slab",
        "stair": "stair",
        "foundation": "substructure",
        "substructure": "substructure",
    }
    _sub_order = ["col", "beam", "slab", "stair", "substructure", "overview_3d"]
    _picked_subs = [_kind_to_sub[it["kind"]] for it in picked_items if it.get("kind") in _kind_to_sub]
    if _picked_subs:
        _earliest_sub = min(_picked_subs, key=lambda s: _sub_order.index(s))
        session_state["_p1_force_input_subtab"] = _earliest_sub

    for it in picked_items:
        st_idx = _resolve_story_index(info, str(it.get("story_name", "")))
        if st_idx >= 0:
            session_state["_p1_force_story_idx"] = st_idx
            break

    return new_draft

def redirect_to_step1_input_tab(
    session_state: Any,
    target_subtab: Optional[str] = None,
    alerts: Optional[List[Dict[str, str]]] = None,
) -> None:
    """
    Chuyển hướng ứng dụng về Bước 1 -> Tab Thông số đầu vào -> đúng sub-tab đầu tiên vừa tăng tiết diện:
    - Hủy xác nhận từ đúng sub-tab bị sửa trở đi (col -> overview_3d), toàn bộ sub-tab Bước 2 (step2_slab..step2_wind)
      và các bước chính Bước 2 -> Bước 6 để buộc xác nhận tuần tự và tính toán lại toàn bộ tải trọng & nội lực.
    """
    from ui.components.sidebar import STEPS
    import core.workflow_state as _wf_mod

    _alias = {
        "column": "col",
        "col": "col",
        "beam": "beam",
        "slab": "slab",
        "stair": "stair",
        "foundation": "substructure",
        "substructure": "substructure",
        "all": "overview_3d",
        "overview_3d": "overview_3d",
    }
    raw_sub = target_subtab or session_state.get("_p1_force_input_subtab") or "col"
    sub_id = _alias.get(str(raw_sub), "col")

    session_state["nav_step"] = STEPS[0]
    session_state["_p1_force_open_input_tab"] = True
    session_state["_p1_force_input_subtab"] = sub_id
    session_state["_need_scroll_top"] = True
    session_state["_scroll_top_nonce"] = int(session_state.get("_scroll_top_nonce", 0)) + 1

    wf = _wf_mod.get_workflow_state(session_state)
    wf["active_step"] = "step1"
    wf["active_p1_top_tab"] = "inputs"
    wf["active_p1_subtab"] = sub_id
    wf["active_p2_subtab"] = "slab"
    if alerts is not None:
        wf["design_feedback_alerts"] = alerts

    ordered_nodes = _wf_mod.ORDERED_NODES
    step2_sub_nodes = getattr(_wf_mod, "STEP2_SUBTAB_NODES", ("step2_slab", "step2_wall", "step2_wind", "step2"))
    reset_node = f"step1_{sub_id}" if f"step1_{sub_id}" in ordered_nodes else "step1_col"
    idx_reset = ordered_nodes.index(reset_node)
    for nid in ordered_nodes[idx_reset:]:
        wf["committed_hashes"].pop(nid, None)
        wf["dirty_flags"][nid] = False
    for p2_nid in step2_sub_nodes:
        wf["committed_hashes"].pop(p2_nid, None)
        wf["dirty_flags"][p2_nid] = False

def sync_upsize_plan_and_return_to_step1(
    info: ProjectInfo,
    session_state: Any,
    plan: Any,
    source_label: str = "Bước 4",
) -> None:
    """
    Hàm dùng chung cho mọi nút đề xuất tăng tiết diện (Bước 3 Drift, Bước 4 Dầm, Bước 4 Cột):
    1. Đồng bộ tiết diện mới vào prelim_draft_selections của Bước 1 (giữ snapshot cũ để báo Đỏ).
    2. Hủy toàn bộ cache & chữ ký Bước 2 -> Bước 6.
    3. Hủy xác nhận từ sub-tab sớm nhất vừa thay đổi ở Bước 1 trở đi + toàn bộ Bước 2 -> Bước 6.
    4. Tự động chuyển về Bước 1 (Thông số đầu vào) để người dùng xác nhận tuần tự qua từng bước.
    """
    k_ecc = float(session_state.get("prelim_k_ecc", 1.25))
    layers = session_state.get("slab_layers", get_default_finishing_layers())

    old_draft = dict(session_state.get("prelim_draft_selections") or {})
    if session_state.get("prelim_applied_snapshot") is None and old_draft:
        session_state["prelim_applied_snapshot"] = {
            k: (int(v[0]), int(v[1])) for k, v in old_draft.items()
        }

    prelim_rep = calc_preliminary_sizing(info, finishing_layers=layers, k_col_eccentricity=k_ecc)
    new_draft = {el.uid: (int(el.cur_b_mm), int(el.cur_h_mm)) for el in prelim_rep.detailed_elements}
    session_state["prelim_draft_selections"] = new_draft
    session_state["prelim_custom_applied"] = True
    session_state["last_prelim_k_ecc"] = k_ecc
    session_state["prelim_reset_rev"] = int(session_state.get("prelim_reset_rev", 0)) + 1
    session_state["layout_rev"] = int(session_state.get("layout_rev", 0)) + 1
    session_state["p1_sw_sync_rev"] = int(session_state.get("p1_sw_sync_rev", 0)) + 1
    if session_state.get("prelim_applied_snapshot") == new_draft:
        session_state["prelim_applied_snapshot"] = None

    changes = list(getattr(plan, "changes", None) or [])
    has_col = any("Cột" in str(getattr(c, "element_kind", "")) for c in changes)
    has_beam = any("Dầm" in str(getattr(c, "element_kind", "")) for c in changes)
    target_sub = "col" if has_col else ("beam" if has_beam else "overview_3d")

    for c in changes:
        st_idx = int(getattr(c, "story_index", -1))
        if st_idx >= 0:
            session_state["_p1_force_story_idx"] = st_idx
            break

    alerts = [
        {
            "element": f"{getattr(c, 'display_id', '')} ({getattr(c, 'story_name', '')})",
            "issue": str(getattr(c, "reason", "")) or f"Tăng tiết diện từ {source_label}",
            "suggestion": f"Đã cập nhật {getattr(c, 'old_b_mm', 0)}×{getattr(c, 'old_h_mm', 0)} → {getattr(c, 'new_b_mm', 0)}×{getattr(c, 'new_h_mm', 0)} mm",
        }
        for c in changes[:10]
    ]

    invalidate_all_design_runs_for_recalc(session_state, clear_p1_widgets=True)
    redirect_to_step1_input_tab(session_state, target_subtab=target_sub, alerts=alerts)

    summary_lines = [
        f"{getattr(c, 'display_id', '')}: {getattr(c, 'old_b_mm', 0)}×{getattr(c, 'old_h_mm', 0)} → {getattr(c, 'new_b_mm', 0)}×{getattr(c, 'new_h_mm', 0)} mm"
        for c in changes[:6]
    ]
    tail = f" (+{len(changes) - 6} cấu kiện khác)" if len(changes) > 6 else ""
    session_state["_workflow_flash_msg"] = (
        f"🔄 Đã cập nhật tăng tiết diện cho **{len(changes)} cấu kiện** từ **{source_label}** "
        f"({'; '.join(summary_lines)}{tail}). "
        f"Vui lòng xác nhận tuần tự từng tab ở **Bước 1 (Thông số đầu vào)** để tính toán lại đồng bộ **Tải trọng (Bước 2) → Nội lực (Bước 3) → Cốt thép (Bước 4)**."
    )

def render_step4_failure_advisor_panel(
    info: ProjectInfo,
    results: ProjectResults,
    failed_items: List[Dict[str, Any]],
    res_sig: str,
    ver: int,
) -> None:
    """Hiển thị bảng cấu kiện KHÔNG ĐẠT cho phép chọn kích thước mới + đọc nguyên nhân/giải pháp + 2 nút Áp dụng / Bỏ qua."""
    from ui.components.step4_failure_advisor import _KEEP_LABEL
    show_key = f"_p4_show_fail_panel_{ver}"
    dismiss_key = f"_p4_fail_dismissed_sig_{ver}"
    if not failed_items or not st.session_state.get(show_key, False):
        return

    with st.container(border=True):
        st.error(
            f"❌ **Cảnh báo ĐỎ: {len(failed_items)} Cấu kiện KHÔNG ĐẠT khả năng chịu tải / biến dạng (TCVN 5574:2018) — Đề xuất Nâng Kích Thước**"
        )
        st.caption(
            "Chọn kích thước nâng cấp phù hợp cho từng cấu kiện bên dưới (hoặc để *Giữ nguyên*), "
            "đọc nguyên nhân & giải pháp ở cột khuyến nghị, sau đó bấm **Áp dụng** để điền tự động về **Bước 1** "
            "hoặc bấm **Bỏ qua** để tiếp tục các bước tiếp theo."
        )

        # Bộ lọc nhanh theo nhóm nếu có nhiều hơn 1 nhóm cấu kiện lỗi
        groups = list(dict.fromkeys(it["group"] for it in failed_items))
        if len(groups) > 1:
            sel_groups = st.multiselect(
                "✍️ Lọc theo nhóm cấu kiện không đạt:",
                groups,
                default=groups,
                key=f"p4_fail_grp_flt_{ver}_{res_sig[:8]}", help="Chọn nhóm cấu kiện (Sàn, Dầm, Cột, Móng, Cầu thang) để tập trung xử lý các mục đang báo không đạt."
            )
            shown_items = [it for it in failed_items if it["group"] in sel_groups]
        else:
            shown_items = failed_items

        # Tiêu đề bảng
        h1, h2, h3, h4 = st.columns([1.15, 0.95, 1.35, 2.35], gap="small")
        h1.markdown("**🤖 Cấu kiện & Tầng**")
        h2.markdown("**🤖 Kích thước hiện tại**")
        h3.markdown("**✍️ Chọn kích thước nâng cấp**")
        h4.markdown("**💡 Khuyến nghị (Nguyên nhân & Giải pháp)**")
        st.divider()

        selected_map: Dict[str, str] = {}
        for idx, item in enumerate(shown_items):
            c1, c2, c3, c4 = st.columns([1.15, 0.95, 1.35, 2.35], gap="small")
            with c1:
                st.markdown(f"**{item['element_id']}**\n\n{item['group']} • {item['story_name']}")
            with c2:
                st.markdown(f"`{item['current_size']}`\n\n❌ **KHÔNG ĐẠT**")
            with c3:
                opts = item["options"]
                def_idx = opts.index(item["recommended_size"]) if item["recommended_size"] in opts else 0
                selected_map[item["uid"]] = st.selectbox(
                    f"Kích thước {item['element_id']}",
                    opts,
                    index=def_idx,
                    label_visibility="collapsed",
                    key=f"p4_fail_pick_{ver}_{res_sig[:8]}_{idx}", help="Chọn kích thước tiết diện nâng cấp cho cấu kiện không đạt (mặc định là phương án đạt chuẩn nhỏ nhất hệ thống đề xuất)."
                )
            with c4:
                st.markdown(
                    f"**Nguyên nhân:** {item['reason']}\n\n"
                    f"**Giải pháp:** {item['solution']}"
                )
            if idx < len(shown_items) - 1:
                st.markdown("<hr style='margin: 6px 0; opacity: 0.25;'>", unsafe_allow_html=True)

        st.divider()
        b_apply, b_skip = st.columns([1.3, 1.0], gap="medium")
        with b_apply:
            render_action_button_marker(False)
            if st.button(
                "🔴 Đồng ý tăng tiết diện & Quay về Bước 1 (Thông số đầu vào)",
                type="primary",
                width="stretch",
                key=f"p4_fail_apply_btn_{ver}_{res_sig[:8]}", help='Thực hiện thao tác: Đồng ý tăng tiết diện & Quay về Bước 1 (Thông số đầu vào).',
            ):
                old_ftype = str(info.soil.foundation_type)
                logs = apply_failed_size_upgrades(info, shown_items, selected_map)
                if logs:
                    ftype_changed = str(info.soil.foundation_type) != old_ftype
                    sync_upgrades_to_step1_draft(
                        info,
                        st.session_state,
                        shown_items,
                        selected_map,
                        foundation_type_changed=ftype_changed,
                    )
                    _alerts = [
                        {
                            "element": f"{it['element_id']} ({it['story_name']})",
                            "issue": it["reason"],
                            "suggestion": f"Đã nâng: {it['current_size']} → {selected_map.get(it['uid'], it['recommended_size'])}",
                        }
                        for it in shown_items
                        if str(selected_map.get(it["uid"], _KEEP_LABEL) or _KEEP_LABEL).strip() not in ("", _KEEP_LABEL)
                    ][:10]
                    invalidate_all_design_runs_for_recalc(st.session_state, clear_p1_widgets=True)
                    redirect_to_step1_input_tab(st.session_state, alerts=_alerts)
                    st.session_state[show_key] = False
                    st.session_state.pop(dismiss_key, None)
                    summary_txt = "; ".join(logs[:6]) + (f" (+{len(logs) - 6} cấu kiện khác)" if len(logs) > 6 else "")
                    st.session_state["_workflow_flash_msg"] = (
                        f"🔄 Đã điền kích thước nâng cấp cho **{len(logs)} cấu kiện** vào **Thông số đầu vào** ({summary_txt}). "
                        f"Vui lòng xác nhận tuần tự qua từng tab ở **Bước 1** để tính toán lại đồng bộ **Bước 2 (Tải trọng) → Bước 3 (Nội lực) → Bước 4 (Cốt thép)**."
                    )
                    try:
                        st.rerun(scope="app")
                    except TypeError:
                        st.rerun()
                else:
                    st.info("Chưa có kích thước nào được thay đổi (đang để 'Giữ nguyên').")
        with b_skip:
            if st.button(
                "⏭️ Bỏ qua cảnh báo & tiếp tục thiết kế",
                width="stretch",
                key=f"p4_fail_skip_btn_{ver}_{res_sig[:8]}", help='Thực hiện thao tác: Bỏ qua cảnh báo & tiếp tục thiết kế (kiểm tra lại thông số sau khi thay đổi).',
            ):
                st.session_state[show_key] = False
                st.session_state[dismiss_key] = res_sig
                st.rerun()
