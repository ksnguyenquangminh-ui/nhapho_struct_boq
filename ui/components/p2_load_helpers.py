"""Các hàm dùng chung (cache truyền tải, preset hoàn thiện, đồng bộ chữ ký) cho Bước 2 — Tải trọng."""

from core.design.section_upsizer import apply_urban_wind_preset
"""Trang 2: Khai báo tải trọng (Sàn, Preset, Tải đặc biệt, Tường, Gió) & Sơ đồ Truyền tải 4 cấp (TCVN 2737:2023)."""

import copy
import hashlib
import json
from dataclasses import asdict
from typing import Any, Dict, List

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config.load_standards import (
    IMPORTANCE_FACTORS,
    LIVE_LOAD_PRESETS,
    TERRAIN_DESCRIPTIONS,
    WIND_ZONES_W0_DAN_M2,
)
from core.analysis.load_transfer import (
    BuildingLoadTransferReport,
    build_full_load_transfer_report,
)
from core.loads.dead_live_load import (
    WALL_MATERIAL_LABELS,
    SlabLayer,
    calc_slab_loads,
    calc_slab_partition_wall_equiv_load,
    calc_wall_line_load,
    get_default_finishing_layers,
    get_default_finishing_presets,
    resolve_finishing_layers_for_preset,
)
from core.loads.wind_load import calc_wind_loads_by_story
from models.project_model import (
    get_story_slab_level_name,
    WALL_BRICK_TYPES,
    WIND_SIDE_EXPOSURE_OPTIONS,
    ProjectInfo,
    SlabLoadConfig,
    SlabPartitionWall,
    SpecialLoadItem,
    generate_default_walls,
    get_wall_height_on_story_beam_m,
)
from models.project_model import resolve_effective_building_grade
from ui.components.p2_ground_loads import (
    build_step2_payload,
    compute_substructure_nodal_loads,
    render_ground_slab_loads_editor,
    render_ground_walls_editor,
)
from ui.workflow_ui import inject_workflow_css, render_confirm_and_nav_bar
from ui.ui_helpers import (
    render_input_auto_legend,
    render_lazy_tab_bar,
    render_zone_header,
)
from utils.calc_notes import build_load_calc_memo, build_load_transfer_memo
from utils.plotting import (
    apply_high_contrast_theme,
    plot_load_transfer_elevation,
    plot_load_transfer_plan,
    plot_load_transfer_theory_diagrams,
    plot_story_framing_plan,
)

_fragment = getattr(st, "fragment", lambda fn: fn)
_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}


def _ensure_slab_layers() -> List[SlabLayer]:
    if "slab_layers" not in st.session_state:
        st.session_state.slab_layers = get_default_finishing_layers()
    return st.session_state.slab_layers


def _invalidate_load_caches() -> None:
    """Xóa đồng bộ toàn bộ cache Bước 2 -> Bước 6 khi bất kỳ thông số tải trọng nào thay đổi."""
    for key in (
        "_lt_cache_key",
        "_lt_cache_report",
        "_prelim_cache_key",
        "_prelim_cache_report",
        "building_analysis",
        "frame_results",
        "wind_results",
        "_p3_analysis_sig",
        "_p4_design_sig",
    ):
        st.session_state.pop(key, None)

    res = st.session_state.get("results")
    if res is not None:
        for attr in ("slab_results", "beam_results", "column_results", "foundation_results", "stair_results", "neck_column_results", "tie_beam_results"):
            val = getattr(res, attr, None)
            if isinstance(val, list):
                val.clear()
        for attr in ("boq_items", "boq_summary"):
            if hasattr(res, attr):
                cur = getattr(res, attr)
                if isinstance(cur, list):
                    cur.clear()
                elif isinstance(cur, dict):
                    cur.clear()


def _compute_lt_cache_key(info: ProjectInfo, layers: List[SlabLayer]) -> str:
    layer_sig = [(l.name, l.thickness_mm, l.unit_weight_kN_m3, l.gamma_f) for l in layers]
    raw = json.dumps(
        {"info": info.to_dict(), "layers": layer_sig},
        sort_keys=True,
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.md5(raw).hexdigest()


def _get_cached_load_transfer_report(
    info: ProjectInfo,
    layers: List[SlabLayer],
) -> BuildingLoadTransferReport:
    key = _compute_lt_cache_key(info, layers)
    if (
        st.session_state.get("_lt_cache_key") == key
        and st.session_state.get("_lt_cache_report") is not None
    ):
        return st.session_state["_lt_cache_report"]

    from utils.perf_cache import cached_load_transfer_report

    rep = cached_load_transfer_report(info, finishing_layers=layers)
    st.session_state["_lt_cache_key"] = key
    st.session_state["_lt_cache_report"] = rep
    return rep


def _available_preset_names(info: ProjectInfo) -> List[str]:
    names = ["Mặc định"] + list(get_default_finishing_presets().keys())
    for k in (info.finishing_presets or {}).keys():
        if k not in names:
            names.append(k)
    return names


def _layer_signature(items: List[SlabLayer]) -> List[tuple]:
    return [
        (x.name.strip(), round(float(x.thickness_mm), 4), round(float(x.unit_weight_kN_m3), 4), round(float(x.gamma_f), 4))
        for x in items
    ]
