"""Động cơ tính chữ ký thay đổi kết cấu & trạng thái đồng bộ quy trình 6 bước + Quản Lý Thi Công."""

import hashlib
import json
from dataclasses import asdict
from typing import (
    Any,
    Dict,
    List,
    Mapping,
    Tuple,
)
import streamlit as st
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


STEPS = [
    "1. Thông Số",
    "2. Tải trọng",
    "3. Tổ hợp & Phân tích Nội lực",
    "4. Thiết kế Cốt thép",
    "5. Bóc tách Khối lượng (BOQ)",
    "6. Xuất Hồ sơ Kỹ thuật",
    "Quản Lý & Nghiệm Thu",
]


def _compute_sigs_light(info: ProjectInfo, layers: List[Any] | None) -> Tuple[str, str]:
    """Trả về (model_sig, struct_sig) khớp tuyệt đối với Bước 3, Bước 4 và Bước 6."""
    info_dict = info.to_dict()
    layer_payload = [asdict(l) if hasattr(l, "__dataclass_fields__") else str(l) for l in (layers or [])]

    raw_full = json.dumps(
        {"project": info_dict, "layers": layer_payload},
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    ).encode("utf-8")
    model_sig = hashlib.md5(raw_full).hexdigest()

    struct_dict = dict(info_dict)
    for meta_k in (
        "project_name",
        "location",
        "address",
        "project_type",
        "client_name",
        "client_phone",
        "design_unit",
        "engineer_name",
        "contractor_name",
        "supervisor_name",
        "permit_number",
        "prelim_area_m2",
        "created_at",
    ):
        struct_dict.pop(meta_k, None)
    raw_struct = json.dumps(
        {"project": struct_dict, "layers": layer_payload},
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    ).encode("utf-8")
    struct_sig = hashlib.md5(raw_struct).hexdigest()
    return model_sig, struct_sig


def _compute_stair_sig_light(sw: Any) -> str:
    payload = (
        bool(sw.enabled),
        str(getattr(sw, "stair_type_code", "2_ve_chu_U")),
        int(sw.bay_ix),
        int(sw.bay_iy),
        bool(sw.full_bay),
        str(sw.span_direction),
        int(sw.start_story_index),
        int(sw.end_story_index),
        int(sw.num_steps),
        float(sw.tread_mm),
        int(sw.waist_mm),
        float(sw.flight_width_m),
        float(sw.landing_width_m),
        int(sw.landing_beam_h_mm),
        int(getattr(sw, "flight1_steps", 12)),
        int(getattr(sw, "middle_flight_steps", 3)),
    )
    return hashlib.md5(str(payload).encode("utf-8")).hexdigest()


def get_workflow_step_statuses(state: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
    """
    Tính trạng thái đồng bộ thời gian thực cho cả 6 bước:
    state code: 'done' (✅) | 'stale' (⚠️) | 'partial' (🟡) | 'pending' (⚪)
    """
    _rid = state.get("_render_run_id") if state is st.session_state else None
    if _rid is not None and st.session_state.get("_wf_status_cache_rid") == _rid:
        _cached = st.session_state.get("_wf_status_cache_val")
        if _cached is not None:
            return _cached

    info: ProjectInfo | None = state.get("project_info")
    results: ProjectResults | None = state.get("results")
    if info is None:
        return {s: {"code": "pending", "icon": "⚪", "detail": "Chưa khởi tạo"} for s in STEPS}

    layers = state.get("slab_layers")
    if layers is None:
        from core.loads.dead_live_load import get_default_finishing_layers

        layers = get_default_finishing_layers()

    model_sig, struct_sig = _compute_sigs_light(info, layers)
    if state is st.session_state:
        st.session_state["_cur_model_sig"] = model_sig
    visited = set(state.get("_visited_steps") or ())

    # Bước 3: FEM
    has_fem = state.get("building_analysis") is not None
    p3_sig = state.get("_p3_solved_sig")
    if not has_fem:
        s3 = {"code": "pending", "icon": "⚪", "detail": "Chưa giải FEM"}
    elif p3_sig not in (None, struct_sig):
        s3 = {"code": "stale", "icon": "⚠️", "detail": "Cần giải lại FEM"}
    else:
        s3 = {"code": "done", "icon": "✅", "detail": "FEM đã đồng bộ"}

    # Bước 1 & Bước 2
    s1_ready = bool(info.stories and info.grid.x_spans_m and info.grid.y_spans_m)
    s1 = (
        {"code": "done", "icon": "✅", "detail": f"{info.num_stories} tầng • {info.total_floor_area_m2} m²"}
        if s1_ready
        else {"code": "pending", "icon": "⚪", "detail": "Chưa thiết lập"}
    )
    s2_done = (state.get("_lt_cache_report") is not None) or (s3["code"] == "done") or (STEPS[1] in visited)
    s2 = (
        {"code": "done", "icon": "✅", "detail": f"Gió vùng {info.wind_zone}"}
        if s2_done
        else {"code": "pending", "icon": "⚪", "detail": "Chưa rà tải trọng"}
    )

    # Bước 4: Thiết kế Cốt thép (4 hạng mục khi chưa bật cầu thang, 5 hạng mục khi bật cầu thang)
    total_4 = 5 if info.stairwell.enabled else 4
    if results is None:
        s4 = {"code": "pending", "icon": "⚪", "detail": f"0/{total_4} hạng mục"}
        done_4 = 0
    else:
        done_4 = sum(
            [
                1 if results.slab_results else 0,
                1 if results.beam_results else 0,
                1 if results.column_results else 0,
                1 if results.foundation_results else 0,
            ]
            + ([1 if results.stair_results else 0] if info.stairwell.enabled else [])
        )
        p4_stale = (
            (bool(results.slab_results) and state.get("p4_slab_sync_sig") not in (None, model_sig))
            or (bool(results.beam_results) and state.get("p4_beam_sync_sig") not in (None, model_sig))
            or (bool(results.column_results) and state.get("p4_col_sync_sig") not in (None, model_sig))
            or (bool(results.foundation_results) and state.get("p4_fnd_sync_sig") not in (None, model_sig))
            or (
                info.stairwell.enabled
                and bool(results.stair_results)
                and results.stair_results[0].get("_stair_sync_sig") not in (None, _compute_stair_sig_light(info.stairwell))
            )
            or (done_4 > 0 and s3["code"] == "stale")
        )
        if done_4 == 0:
            s4 = {"code": "pending", "icon": "⚪", "detail": f"Chưa tính thép (0/{total_4})"}
        elif p4_stale:
            s4 = {"code": "stale", "icon": "⚠️", "detail": f"Cũ ({done_4}/{total_4}) — cần chạy lại"}
        elif done_4 < total_4:
            s4 = {"code": "partial", "icon": "🟡", "detail": f"Mới tính {done_4}/{total_4} hạng mục"}
        else:
            s4 = {"code": "done", "icon": "✅", "detail": f"Đủ {total_4}/{total_4} hạng mục"}

    # Bước 5: BOQ & BBS
    has_boq = state.get("boq_report") is not None
    if not has_boq:
        s5 = {"code": "pending", "icon": "⚪", "detail": "Chưa bóc tách BOQ"}
    else:
        boq_stale = s3["code"] == "stale" or s4["code"] == "stale"
        if not boq_stale and results is not None and state.get("boq_sync_sig") is not None:
            from core.boq import BOQSettings
            from ui.pages.p5_boq import compute_boq_sync_sig

            boq_cfg = state.get("boq_settings") or BOQSettings()
            if state.get("boq_sync_sig") != compute_boq_sync_sig(info, results, boq_cfg):
                boq_stale = True
        if boq_stale:
            s5 = {"code": "stale", "icon": "⚠️", "detail": "BOQ cũ — cần chạy lại"}
        else:
            s5 = {"code": "done", "icon": "✅", "detail": "BOQ & BBS đã khớp"}

    # Bước 6: Xuất hồ sơ
    if s3["code"] == "done" and s4["code"] == "done" and s5["code"] == "done":
        s6 = {"code": "done", "icon": "✅", "detail": "Sẵn sàng xuất trọn bộ"}
    elif "stale" in (s3["code"], s4["code"], s5["code"]):
        s6 = {"code": "stale", "icon": "⚠️", "detail": "Có mục cần cập nhật"}
    elif s4["code"] in ("done", "partial") or s5["code"] == "done":
        s6 = {"code": "partial", "icon": "🟡", "detail": "Có thể xuất bản nháp"}
    else:
        s6 = {"code": "pending", "icon": "⚪", "detail": "Chờ hoàn tất Bước 3–5"}

    _sm_sb = getattr(info, "site_management", None)
    if _sm_sb is not None and (getattr(_sm_sb, "diary_entries", None) or getattr(_sm_sb, "acceptance_records", None)):
        _n_dk_sb = len(getattr(_sm_sb, "diary_entries", None) or [])
        _n_nt_sb = sum(1 for _a in (getattr(_sm_sb, "acceptance_records", None) or []) if getattr(_a, "status", "") == "Đạt")
        s7 = {"code": "done", "icon": "✅", "detail": f"{_n_dk_sb} ngày nhật ký • {_n_nt_sb} BB đạt"}
    elif _sm_sb is not None and getattr(_sm_sb, "mode", ""):
        s7 = {"code": "partial", "icon": "🟡", "detail": "Đang quản lý công trường"}
    else:
        s7 = {"code": "pending", "icon": "📋", "detail": "Luôn mở — Chọn quản lý mới hoặc sau 6 bước"}

    _res = {
        STEPS[0]: s1,
        STEPS[1]: s2,
        STEPS[2]: s3,
        STEPS[3]: s4,
        STEPS[4]: s5,
        STEPS[5]: s6,
        STEPS[6]: s7,
    }
    if _rid is not None:
        st.session_state["_wf_status_cache_rid"] = _rid
        st.session_state["_wf_status_cache_val"] = _res
    return _res
