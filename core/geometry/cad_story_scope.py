"""Đồng bộ phạm vi chỉnh sửa đa tầng kiểu ETABS (1 Tầng / Tầng điển hình / Mọi tầng) — Đợt 101–102A.

Thuần Python (0 import streamlit, 0 import ui).
Dùng chung cho cả 3 Tab CAD: Cột, Dầm và Sàn, kèm đồng bộ/dọn sạch bộ đệm `draft` tầng đích để tránh nhảy lại kích thước cũ.
"""

from __future__ import annotations

import copy
from typing import Any, Dict, Iterable, List, Optional, Tuple

from core.geometry.column_cad_sync import get_story_custom_columns, sync_cad_planted_columns_to_project
from core.geometry.layout_resolver import sync_story_column_layout
from core.geometry.slab_cad_sync import BALCONY_BEAM_PREFIX, sync_balcony_beams_to_story
from core.room_function_catalog import sync_bay_function_to_load_config
from models.project_submodels import StoryBeam, make_story_tag

EDIT_SCOPE_ONE = "one"
EDIT_SCOPE_TYPICAL = "typical"
EDIT_SCOPE_ALL = "all"
VALID_EDIT_SCOPES = (EDIT_SCOPE_ONE, EDIT_SCOPE_TYPICAL, EDIT_SCOPE_ALL)
EDIT_SCOPE_LABELS = {
    EDIT_SCOPE_ONE: "1 Tầng",
    EDIT_SCOPE_TYPICAL: "Tầng điển hình",
    EDIT_SCOPE_ALL: "Mọi tầng",
}


def purge_story_draft_keys(
    draft: Optional[Dict[str, Tuple[int, int]]],
    story_indices: Iterable[int],
    cat_prefixes: Tuple[str, ...],
) -> int:
    """Xóa các khóa bộ đệm `draft` cũ thuộc tầng đích để tầng đích nạp đúng tiết diện b×h mới vừa đồng bộ."""
    if not isinstance(draft, dict) or not draft:
        return 0
    tags = {
        ("Hầm" if int(i) < 0 else make_story_tag(int(i)))
        for i in story_indices
    }
    tag_tokens = {f"-{t}" for t in tags} | {f"::{t}" for t in tags} | {f"_{t}_" for t in tags} | {f" {t}" for t in tags}
    to_del: List[str] = []
    for k in list(draft.keys()):
        ks = str(k)
        ks_low = ks.lower()
        if cat_prefixes and not any(p in ks_low for p in cat_prefixes):
            continue
        if any(tok in ks for tok in tag_tokens) or any(ks.endswith(t) for t in tags):
            to_del.append(k)
    for k in to_del:
        draft.pop(k, None)
    return len(to_del)


def resolve_target_story_indices(
    info: Any,
    source_story_index: int,
    edit_scope: str,
    include_basement_in_all: bool = False,
) -> List[int]:
    """Xác định danh sách chỉ số tầng chịu ảnh hưởng theo công tắc phạm vi ETABS."""
    scope = str(edit_scope or EDIT_SCOPE_ONE).strip().lower()
    if scope not in VALID_EDIT_SCOPES:
        scope = EDIT_SCOPE_ONE
    stories = getattr(info, "stories", None) or []
    n_st = len(stories)
    src = int(source_story_index)
    has_bm = bool(include_basement_in_all and getattr(getattr(info, "basement", None), "enabled", False))

    if scope == EDIT_SCOPE_ONE or n_st == 0:
        return [src]

    if scope == EDIT_SCOPE_ALL:
        out = ([-1] if has_bm else []) + list(range(n_st))
        if src not in out:
            out.insert(0, src)
        return out

    if src < 0 or src >= n_st:
        return [src]
    if bool(getattr(stories[src], "is_roof", False)):
        return [src]
    typical = [i for i, st in enumerate(stories) if not bool(getattr(st, "is_roof", False))]
    if src not in typical:
        typical.insert(0, src)
    return typical


def propagate_column_commit_by_scope(
    info: Any,
    source_story_index: int,
    edit_scope: str,
    lock_state: bool = True,
    draft: Optional[Dict[str, Tuple[int, int]]] = None,
) -> List[int]:
    """Nhân bản bố trí cột đã chốt từ tầng nguồn sang các tầng thuộc phạm vi ETABS."""
    targets = resolve_target_story_indices(info, source_story_index, edit_scope, include_basement_in_all=True)
    others = [t for t in targets if t != int(source_story_index)]
    if not others:
        return []

    src = int(source_story_index)
    src_lay = copy.deepcopy(sync_story_column_layout(info, src, mutate=False))
    src_cust = copy.deepcopy(get_story_custom_columns(info, src))
    if src == -1 and getattr(info, "basement", None) is not None:
        src_sec = copy.deepcopy(getattr(info.basement, "column_sections", {}) or {})
    elif 0 <= src < len(info.stories):
        src_sec = copy.deepcopy(getattr(info.stories[src], "column_sections", {}) or {})
    else:
        src_sec = {}

    for t_idx in others:
        if t_idx == -1 and getattr(info, "basement", None) is not None:
            info.basement.column_layout = copy.deepcopy(src_lay)
            info.basement.column_sections = copy.deepcopy(src_sec)
            info.basement.custom_columns = copy.deepcopy(src_cust)
        elif 0 <= t_idx < len(info.stories):
            st_t = info.stories[t_idx]
            st_t.column_layout = copy.deepcopy(src_lay)
            st_t.column_sections = copy.deepcopy(src_sec)
            st_t.custom_columns = copy.deepcopy(src_cust)
        info.set_column_draw_confirmed(t_idx, True)
        info.set_column_cad_locked(t_idx, bool(lock_state))

    purge_story_draft_keys(draft, others, ("col", "cột"))
    sync_cad_planted_columns_to_project(info)
    return others


def propagate_beam_commit_by_scope(
    info: Any,
    source_story_index: int,
    edit_scope: str,
    lock_state: bool = True,
    draft: Optional[Dict[str, Tuple[int, int]]] = None,
) -> List[int]:
    """Nhân bản bố trí dầm (gồm loại KC, biên/giữa, end_release, b×h và dầm phụ/console) sang các tầng thuộc phạm vi ETABS."""
    targets = resolve_target_story_indices(info, source_story_index, edit_scope, include_basement_in_all=False)
    others = [t for t in targets if t != int(source_story_index) and 0 <= t < len(info.stories)]
    if not others or not (0 <= int(source_story_index) < len(info.stories)):
        return []

    src_st = info.stories[int(source_story_index)]
    src_grid = {
        b.beam_id: (
            b.label,
            b.beam_type,
            b.position_role,
            str(getattr(b, "end_release", "semi_fixed") or "semi_fixed"),
            int(b.b_mm),
            int(b.h_mm),
            bool(b.active),
        )
        for b in src_st.beams
        if not b.is_secondary
    }
    src_secs = [copy.deepcopy(b) for b in src_st.beams if b.is_secondary and b.active]
    # Đồng bộ kích thước dầm console/môi vào balcony_configs tầng đích nếu có BCBM-* để tránh Tab Sàn ghi đè về 150×250
    bc_dim_by_code: Dict[str, Dict[str, Tuple[int, int]]] = {}
    for sb in src_secs:
        bid = str(sb.beam_id)
        if bid.startswith(BALCONY_BEAM_PREFIX):
            parts = bid[len(BALCONY_BEAM_PREFIX):].split("-")
            if parts:
                code_s = parts[0]
                role_k = "edge" if bid.endswith("-EDGE") else "console"
                bc_dim_by_code.setdefault(code_s, {})[role_k] = (int(sb.b_mm), int(sb.h_mm))
    code_to_bc_key = {"Tr": "BC-FRONT", "S": "BC-REAR", "T": "BC-LEFT", "P": "BC-RIGHT"}

    if not isinstance(getattr(info, "beam_draw_confirmed", None), dict):
        info.beam_draw_confirmed = {}

    for t_idx in others:
        st_t = info.stories[t_idx]
        kept_grid: List[StoryBeam] = []
        for bm in st_t.beams:
            if not bm.is_secondary:
                if bm.beam_id in src_grid:
                    lbl_s, bt_s, pr_s, rel_s, bb_s, bh_s, act_s = src_grid[bm.beam_id]
                    bm.label = lbl_s
                    bm.beam_type = bt_s
                    bm.position_role = pr_s
                    bm.end_release = rel_s
                    bm.b_mm = bb_s
                    bm.h_mm = bh_s
                    bm.active = act_s
                kept_grid.append(bm)
        cloned_secs: List[StoryBeam] = []
        for k_i, sb in enumerate(src_secs, start=1):
            cb = copy.deepcopy(sb)
            if not str(cb.beam_id).startswith(BALCONY_BEAM_PREFIX):
                cb.beam_id = f"DP-{t_idx}-SC{k_i}"
            cloned_secs.append(cb)
        st_t.beams = kept_grid + cloned_secs

        if bc_dim_by_code and isinstance(getattr(st_t, "balcony_configs", None), dict):
            for code_s, dims_map in bc_dim_by_code.items():
                bc_k = code_to_bc_key.get(code_s)
                if bc_k and isinstance(st_t.balcony_configs.get(bc_k), dict):
                    if "console" in dims_map:
                        st_t.balcony_configs[bc_k]["console_b_mm"] = dims_map["console"][0]
                        st_t.balcony_configs[bc_k]["console_h_mm"] = dims_map["console"][1]
                    if "edge" in dims_map:
                        st_t.balcony_configs[bc_k]["edge_b_mm"] = dims_map["edge"][0]
                        st_t.balcony_configs[bc_k]["edge_h_mm"] = dims_map["edge"][1]

        info.beam_draw_confirmed[str(t_idx)] = True
        info.set_beam_cad_locked(t_idx, bool(lock_state))

    purge_story_draft_keys(draft, others, ("beam", "dầm", "dp", "dc", "dd"))
    return others


def propagate_slab_commit_by_scope(
    info: Any,
    source_story_index: int,
    edit_scope: str,
    lock_state: bool = True,
    draft: Optional[Dict[str, Tuple[int, int]]] = None,
) -> Tuple[List[int], int]:
    """Nhân bản bố trí sàn (ô con, sàn 4 điểm, ban công, lỗ mở & tự đồng bộ dầm BC) sang các tầng thuộc phạm vi ETABS."""
    targets = resolve_target_story_indices(info, source_story_index, edit_scope, include_basement_in_all=False)
    others = [t for t in targets if t != int(source_story_index) and 0 <= t < len(info.stories)]
    if not others or not (0 <= int(source_story_index) < len(info.stories)):
        return [], 0

    src = info.stories[int(source_story_index)]
    if not isinstance(getattr(info, "slab_draw_confirmed", None), dict):
        info.slab_draw_confirmed = {}

    extra_bc_beams = 0
    for t_idx in others:
        st_t = info.stories[t_idx]
        st_t.bay_modes = dict(src.bay_modes)
        st_t.bay_thickness_mm = dict(src.bay_thickness_mm)
        st_t.bay_functions = dict(getattr(src, "bay_functions", {}) or {})
        for k_fn, v_fn in st_t.bay_functions.items():
            sync_bay_function_to_load_config(st_t, k_fn, v_fn, overwrite_custom=True)
        st_t.front_cantilever_m, st_t.front_cantilever_h_mm = float(src.front_cantilever_m), int(src.front_cantilever_h_mm)
        st_t.rear_cantilever_m, st_t.rear_cantilever_h_mm = float(src.rear_cantilever_m), int(src.rear_cantilever_h_mm)
        st_t.left_cantilever_m, st_t.left_cantilever_h_mm = float(src.left_cantilever_m), int(src.left_cantilever_h_mm)
        st_t.right_cantilever_m, st_t.right_cantilever_h_mm = float(src.right_cantilever_m), int(src.right_cantilever_h_mm)
        st_t.slab_openings = copy.deepcopy(getattr(src, "slab_openings", []) or [])
        st_t.slab_subpanel_overrides = copy.deepcopy(getattr(src, "slab_subpanel_overrides", {}) or {})
        st_t.custom_slabs = copy.deepcopy(getattr(src, "custom_slabs", []) or [])
        st_t.balcony_configs = copy.deepcopy(getattr(src, "balcony_configs", {}) or {})
        extra_bc_beams += sync_balcony_beams_to_story(info, st_t, t_idx)
        info.slab_draw_confirmed[str(t_idx)] = True
        info.set_slab_cad_locked(t_idx, bool(lock_state))

    purge_story_draft_keys(draft, others, ("slab", "sàn", "bc-", "beam", "dầm"))
    return others, extra_bc_beams
