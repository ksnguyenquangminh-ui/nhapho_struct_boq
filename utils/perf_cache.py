"""Lớp đệm hiệu năng tập trung dùng `@st.cache_data` khóa theo chữ ký MD5 dữ liệu (P0.3)."""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Any, Callable, Dict, List, Optional

import streamlit as st

logger = logging.getLogger(__name__)


def compute_md5_sig(payload: Any) -> str:
    """Tính chữ ký MD5 ổn định cho mọi cấu trúc dữ liệu (dict/list/tuple/scalar)."""
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.md5(raw).hexdigest()


def compute_info_sig(info: Any) -> str:
    data = info.to_dict() if hasattr(info, "to_dict") else info
    return compute_md5_sig(data)


def compute_results_sig(results: Any) -> str:
    if results is None:
        return "none"
    data = results.to_dict() if hasattr(results, "to_dict") else results
    return compute_md5_sig(data)


def compute_layers_sig(layers: Any) -> str:
    if not layers:
        return "default"
    sig_items = [
        (
            getattr(l, "name", ""),
            round(float(getattr(l, "thickness_mm", 0.0) or 0.0), 4),
            round(float(getattr(l, "unit_weight_kN_m3", 0.0) or 0.0), 4),
            round(float(getattr(l, "gamma_f", 1.0) or 1.0), 4),
        )
        for l in layers
    ]
    return compute_md5_sig(sig_items)


# ------------------------------------------------------------------------------
# 1. TRUYỀN TẢI 4 CẤP & TẢI CHÂN CỘT
# ------------------------------------------------------------------------------
@st.cache_data(show_spinner=False, max_entries=16, ttl=900)
def _cached_load_transfer_impl(cache_sig: str, _info: Any, _finishing_layers: Any) -> Any:
    from core.analysis.load_transfer import build_full_load_transfer_report

    return build_full_load_transfer_report(_info, finishing_layers=_finishing_layers)


def cached_load_transfer_report(info: Any, finishing_layers: Any = None) -> Any:
    sig = compute_md5_sig({"info": compute_info_sig(info), "layers": compute_layers_sig(finishing_layers)})
    return _cached_load_transfer_impl(sig, info, finishing_layers)


@st.cache_data(show_spinner=False, max_entries=16, ttl=900)
def _cached_column_base_loads_impl(cache_sig: str, _info: Any, _finishing_layers: Any) -> Any:
    from core.analysis.load_transfer import compute_all_column_base_loads

    return compute_all_column_base_loads(info=_info, finishing_layers=_finishing_layers)


def cached_column_base_loads(info: Any, finishing_layers: Any = None) -> Any:
    sig = compute_md5_sig({"info": compute_info_sig(info), "layers": compute_layers_sig(finishing_layers)})
    return _cached_column_base_loads_impl(sig, info, finishing_layers)


# ------------------------------------------------------------------------------
# 2. MẶT BẰNG TÁCH LỚP 2D (BƯỚC 1)
# ------------------------------------------------------------------------------
@st.cache_data(show_spinner=False, max_entries=32, ttl=900)
def _cached_layered_plan_impl(cache_sig: str, _builder: Callable[[], Any]) -> Any:
    return _builder()


def _current_drawing_bg_tag() -> str:
    """Trả về tag nền bản vẽ hiện hành ('D' hoặc 'L') để cache figure tự phân tách 100% giữa Sáng và Tối."""
    try:
        if "plan_dark_bg" in st.session_state:
            return "D" if bool(st.session_state["plan_dark_bg"]) else "L"
        from ui.ui_theme_css import is_light_theme

        return "L" if is_light_theme() else "D"
    except Exception:
        return "D"


def cached_layered_plan_figure(cache_sig: str, builder: Callable[[], Any]) -> Any:
    return _cached_layered_plan_impl(f"{cache_sig}|bg={_current_drawing_bg_tag()}", builder)


# ------------------------------------------------------------------------------
# 3. MÔ HÌNH 3D THREE.JS (HTML)
# ------------------------------------------------------------------------------
@st.cache_data(show_spinner=False, max_entries=16, ttl=900)
def _cached_building_3d_html_impl(
    cache_sig: str,
    _info: Any,
    _results: Any,
    dark_bg: bool,
    chart_height: int,
    default_color_mode: str,
    show_status_mode: bool,
    controls_bottom: bool,
    show_xray: bool = True,
    floating_info: bool = False,
    only_drawn: bool = False,
) -> str:
    from core.design.status_map_3d import enrich_3d_catalog_with_design_results
    from ui.components.model_3d_viewer import _build_scene_core, build_interactive_3d_html

    fig_3d, catalog, scene_payload = _build_scene_core(
        _info,
        show_slabs=True,
        show_beams=True,
        show_columns=True,
        show_foundations=True,
        show_stairs=True,
        show_level_markers=True,
        show_wireframe=False,
        show_pickers=False,
        dark_bg=dark_bg,
        height=chart_height,
        only_drawn=only_drawn,
    )
    st_stats = enrich_3d_catalog_with_design_results(_info, catalog, _results)
    scene_payload["status_stats"] = st_stats
    scene_payload["default_color_mode"] = default_color_mode if show_status_mode else "type"
    return build_interactive_3d_html(
        fig_3d,
        catalog,
        dark_bg=dark_bg,
        chart_height=chart_height,
        scene_payload=scene_payload,
        show_status_mode=show_status_mode,
        controls_bottom=controls_bottom, show_xray=show_xray, floating_info=floating_info)


def cached_building_3d_html(
    info: Any,
    results: Any = None,
    *,
    dark_bg: bool = True,
    chart_height: int = 520,
    default_color_mode: str = "type",
    show_status_mode: bool = True,
    controls_bottom: bool = False, show_xray: bool = True, floating_info: bool = False, only_drawn: bool = False) -> str:
    sig = compute_md5_sig(
        {
            "info": compute_info_sig(info),
            "results": compute_results_sig(results),
            "dark_bg": bool(dark_bg),
            "chart_height": int(chart_height),
            "default_color_mode": str(default_color_mode),
            "show_status_mode": bool(show_status_mode),
            "controls_bottom": bool(controls_bottom), "show_xray": bool(show_xray), "floating_info": bool(floating_info), "only_drawn": bool(only_drawn),
            "draw_state": (getattr(info, "column_draw_confirmed_by_story", {}), getattr(info, "beam_draw_confirmed", {}), getattr(info, "slab_draw_confirmed", {}), (getattr(getattr(info, "soil", None), "foundation_layout", {}) or {}).get("prelim_suggested", False), (getattr(getattr(info, "soil", None), "foundation_layout", {}) or {}).get("fnd_confirm_rev", 0)),
        }
    )
    return _cached_building_3d_html_impl(
        sig,
        info,
        results,
        bool(dark_bg),
        int(chart_height),
        str(default_color_mode),
        bool(show_status_mode),
        bool(controls_bottom),
        only_drawn=bool(only_drawn),
    )


# ------------------------------------------------------------------------------
# 4. BBS & TỐI ƯU CẮT THÉP CÂY 11.7m
# ------------------------------------------------------------------------------
@st.cache_data(show_spinner=False, max_entries=16, ttl=900)
def _cached_bbs_items_impl(
    cache_sig: str,
    _info: Any,
    _results: Any,
    tie_beam_b_mm: int,
    tie_beam_h_mm: int,
    tie_beam_d_mm: int,
) -> List[Any]:
    from core.rebar_bbs_generator import generate_project_bbs_items

    return generate_project_bbs_items(_info, _results, tie_beam_b_mm, tie_beam_h_mm, tie_beam_d_mm)


def cached_bbs_items(
    info: Any,
    results: Any,
    tie_beam_b_mm: int = 200,
    tie_beam_h_mm: int = 350,
    tie_beam_d_mm: int = 16,
) -> List[Any]:
    sig = compute_md5_sig(
        {
            "info": compute_info_sig(info),
            "results": compute_results_sig(results),
            "dk": (int(tie_beam_b_mm), int(tie_beam_h_mm), int(tie_beam_d_mm)),
        }
    )
    return _cached_bbs_items_impl(sig, info, results, int(tie_beam_b_mm), int(tie_beam_h_mm), int(tie_beam_d_mm))


@st.cache_data(show_spinner=False, max_entries=24, ttl=900)
def _cached_rebar_cutting_impl(
    cache_sig: str,
    _items: List[Any],
    stock_len_m: float,
    kerf_m: float,
    lap_multiplier: float,
    reusable_min_m: float,
) -> Dict[str, Any]:
    from core.rebar_bbs_cutting import optimize_rebar_cutting

    return optimize_rebar_cutting(
        _items,
        stock_len_m=stock_len_m,
        kerf_m=kerf_m,
        lap_multiplier=lap_multiplier,
        reusable_min_m=reusable_min_m,
    )


def cached_rebar_cutting(
    items: List[Any],
    *,
    stock_len_m: float = 11.7,
    kerf_m: float = 0.005,
    lap_multiplier: float = 40.0,
    reusable_min_m: float = 1.0,
) -> Dict[str, Any]:
    items_sig = [
        (
            getattr(it, "mark", ""),
            getattr(it, "diameter_mm", 0),
            getattr(it, "shape_code", ""),
            getattr(it, "cut_length_mm", 0),
            getattr(it, "bars_per_elem", 0),
            getattr(it, "num_elems", 0),
        )
        for it in (items or [])
    ]
    sig = compute_md5_sig(
        {
            "items": items_sig,
            "stock_len_m": round(float(stock_len_m), 4),
            "kerf_m": round(float(kerf_m), 5),
            "lap_multiplier": round(float(lap_multiplier), 2),
            "reusable_min_m": round(float(reusable_min_m), 4),
        }
    )
    return _cached_rebar_cutting_impl(
        sig,
        items,
        float(stock_len_m),
        float(kerf_m),
        float(lap_multiplier),
        float(reusable_min_m),
    )


# ------------------------------------------------------------------------------
# 5. HÌNH ẢNH PNG THUYẾT MINH WORD (PILLOW)
# ------------------------------------------------------------------------------
@st.cache_data(show_spinner=False, max_entries=32, ttl=900)
def _cached_png_by_sig(kind: str, cache_sig: str, _render_fn: Callable[[], Optional[bytes]]) -> Optional[bytes]:
    return _render_fn()


def cached_structural_plan_png(info: Any, render_impl: Callable[[Any], bytes]) -> bytes:
    sig = compute_info_sig(info)
    out = _cached_png_by_sig("structural_plan", sig, lambda: render_impl(info))
    return out if out is not None else b""


def cached_frame_moment_envelope_png(bundle: Any, render_impl: Callable[[Any], Optional[bytes]]) -> Optional[bytes]:
    if bundle is None or not getattr(bundle, "combo_solutions", None):
        return None
    node_sig = [(n.id, round(float(n.x_m), 4), round(float(n.y_m), 4)) for n in getattr(bundle, "nodes", [])]
    mem_sig = [(m.id, m.node_i, m.node_j, m.member_type, m.b_mm, m.h_mm) for m in getattr(bundle, "members", [])]
    combo_sig = {}
    for cname, sol in (getattr(bundle, "combo_solutions", {}) or {}).items():
        mforces = getattr(sol, "member_forces", {}) or {}
        combo_sig[str(cname)] = {
            str(mid): (
                round(float(min(mf.M_kNm)), 3) if getattr(mf, "M_kNm", None) else 0.0,
                round(float(max(mf.M_kNm)), 3) if getattr(mf, "M_kNm", None) else 0.0,
            )
            for mid, mf in mforces.items()
        }
    sig = compute_md5_sig(
        {
            "title": getattr(bundle, "frame_title", ""),
            "nodes": node_sig,
            "members": mem_sig,
            "combos": combo_sig,
        }
    )
    return _cached_png_by_sig("frame_moment_env", sig, lambda: render_impl(bundle))


def cached_beam_elevation_png(
    info: Any,
    beam_results: List[Dict[str, Any]],
    render_impl: Callable[[Any, List[Dict[str, Any]]], Optional[bytes]],
) -> Optional[bytes]:
    if not beam_results:
        return None
    sig = compute_md5_sig({"info": compute_info_sig(info), "beams": beam_results})
    return _cached_png_by_sig("beam_elevation", sig, lambda: render_impl(info, beam_results))


def cached_column_nm_png(
    info: Any,
    col_rec: Dict[str, Any],
    render_impl: Callable[[Any, Dict[str, Any]], Optional[bytes]],
) -> Optional[bytes]:
    if not col_rec:
        return None
    sig = compute_md5_sig(
        {
            "concrete": getattr(getattr(info, "materials", None), "concrete_grade", ""),
            "rebar": getattr(getattr(info, "materials", None), "main_rebar_grade", ""),
            "col_rec": col_rec,
        }
    )
    return _cached_png_by_sig("column_nm", sig, lambda: render_impl(info, col_rec))



# ------------------------------------------------------------------------------
# 6. BIEU DO PLOTLY 2D/3D NANG (CACHE THEO CHU KY DU LIEU)
# ------------------------------------------------------------------------------
@st.cache_data(show_spinner=False, max_entries=48, ttl=900)
def _cached_plotly_figure_impl(kind: str, cache_sig: str, _builder: Callable[[], Any]) -> Any:
    return _builder()


def cached_plotly_figure(kind: str, payload: Any, builder: Callable[[], Any]) -> Any:
    """Đệm figure Plotly (2D/3D) theo chữ ký MD5 của payload đầu vào + trạng thái nền Sáng/Tối hiện hành."""
    sig = payload if isinstance(payload, str) and len(payload) == 32 else compute_md5_sig(payload)
    return _cached_plotly_figure_impl(str(kind), f"{sig}|bg={_current_drawing_bg_tag()}", builder)


def clear_figure_caches() -> None:
    """Xóa sạch bộ đệm hình vẽ 2D/3D khi người dùng đổi chủ đề Sáng ↔ Tối."""
    for fn in (_cached_layered_plan_impl, _cached_plotly_figure_impl, _cached_building_3d_html_impl):
        try:
            fn.clear()
        except Exception as exc:
            logger.debug("Bỏ qua xóa bộ đệm %s: %s", getattr(fn, "__name__", fn), exc)


def clear_all_perf_caches() -> None:
    """Xóa toàn bộ bộ đệm `@st.cache_data` của lớp hiệu năng (hữu ích cho kiểm thử & làm mới)."""
    for fn in (
        _cached_load_transfer_impl,
        _cached_column_base_loads_impl,
        _cached_layered_plan_impl,
        _cached_building_3d_html_impl,
        _cached_bbs_items_impl,
        _cached_rebar_cutting_impl,
        _cached_png_by_sig,
        _cached_plotly_figure_impl,
    ):
        fn.clear()


def evict_heavy_export_caches(
    session_state: Any,
    keep_step: Optional[str] = None,
    clear_all_project_caches: bool = False,
) -> int:
    """
    Giải phóng bộ đệm tệp nhị phân lớn (Word/PDF/Excel/DXF/ZIP) khỏi st.session_state
    khi chuyển bước hoặc mở dự án mới để tránh tràn giới hạn ~1 GB RAM trên Streamlit Cloud.
    """
    import gc

    removed = 0
    if clear_all_project_caches:
        keys = (
            "_p6_export_cache_bundle",
            "_p6_export_cache_sig",
            "_p6_dl_done",
            "_p5_grp_cmp_data",
            "_p5_grp_cmp_sig",
            "boq_final_bundle",
            "boq_report",
            "boq_sync_sig",
            "boq_bbs_sync_info",
            "boq_effective_results",
            "boq_grouping_mode",
            "_sb_proj_bytes_key",
            "_sb_proj_bytes_val",
        )
        for k in keys:
            if k in session_state:
                session_state.pop(k, None)
                removed += 1
        if removed:
            gc.collect()
        return removed

    step_str = str(keep_step or "")
    if "6." not in step_str:
        for k in ("_p6_export_cache_bundle", "_p6_export_cache_sig"):
            if k in session_state:
                session_state.pop(k, None)
                removed += 1
    if removed:
        gc.collect()
    return removed


def evict_session_memory_for_public_web(
    session_state: Any,
    active_branch: str,
    active_step: str = "",
    force: bool = False,
) -> Dict[str, Any]:
    """Dọn bộ nhớ phiên tự động cho chế độ PUBLIC_WEB_MODE=1 (xóa cache phiên bản cũ & nhánh không hoạt động)."""
    import gc
    from core.public_web_guard import PUBLIC_WEB_LIMITS, is_public_web_mode

    cur_ver = int(session_state.get("project_version", 0) or 0)
    removed_keys: List[str] = []

    # Luôn dọn các khóa đệm gắn version cũ (_cache_{old_ver}) kể cả khi chạy máy cục bộ
    stale_prefixes = (
        "_zamil_fem_cache_",
        "_zamil_fem3d_cache_",
        "_zamil_design_cache_",
        "_zamil_cb_cache_",
        "_st_fem_cache_",
        "_st_fem3d_cache_",
        "_st_design_cache_",
        "_st_cb_cache_",
        "_home_rc_vs_steel_result_",
        "_mep_input_",
        "_mep_result_",
        "_mep_result_sig_",
        "_mep_export_cache_",
    )
    for k in list(session_state.keys()):
        ks = str(k)
        for pref in stale_prefixes:
            if ks.startswith(pref):
                suffix = ks[len(pref):]
                if suffix.isdigit() and int(suffix) != cur_ver:
                    session_state.pop(k, None)
                    removed_keys.append(ks)
                break

    web_on = is_public_web_mode() or bool(force)
    gc_ran = False
    if web_on:
        # 1. Dọn gói xuất hồ sơ nặng khi rời Bước 6
        n_exp = evict_heavy_export_caches(session_state, keep_step=active_step)
        if n_exp > 0:
            removed_keys.append(f"_evicted_exports({n_exp})")
            gc_ran = True

        br = str(active_branch or "home").lower()
        # 2. Dọn bộ đệm nhánh không hoạt động để tiết kiệm RAM đa người dùng
        if br == "design_steel":
            for k in (
                "building_analysis",
                "building_analysis_2d",
                "building_analysis_3d",
                "frame_bundle",
                "_p3_pv_bundle",
                "_p6_export_cache_bundle",
                "boq_final_bundle",
                "_sb_proj_bytes_val",
            ):
                if k in session_state:
                    session_state.pop(k, None)
                    removed_keys.append(k)
        elif br in ("design_townhouse", "design"):
            for k in list(session_state.keys()):
                ks = str(k)
                if ks.startswith(("_zamil_fem", "_zamil_design", "_zamil_cb", "_st_fem", "_st_design", "_st_cb")):
                    session_state.pop(k, None)
                    removed_keys.append(ks)
        elif br == "design_mep":
            for k in (
                "building_analysis",
                "building_analysis_2d",
                "building_analysis_3d",
                "frame_bundle",
                "_p3_pv_bundle",
                "_p6_export_cache_bundle",
            ):
                if k in session_state:
                    session_state.pop(k, None)
                    removed_keys.append(k)
        elif br == "home":
            for k in ("_p6_export_cache_bundle", "_sb_proj_bytes_val", "_p3_pv_bundle"):
                if k in session_state:
                    session_state.pop(k, None)
                    removed_keys.append(k)

        render_cnt = int(session_state.get("_render_run_id", 0) or 0)
        gc_every = max(1, int(PUBLIC_WEB_LIMITS["gc_every_n_renders"]))
        if removed_keys or (render_cnt > 0 and render_cnt % gc_every == 0):
            gc.collect()
            gc_ran = True
    elif removed_keys:
        gc.collect()
        gc_ran = True

    return {
        "public_web_mode": web_on,
        "removed_keys": removed_keys,
        "removed_count": len(removed_keys),
        "gc_ran": gc_ran,
    }
