"""
ui/components/p2_ground_loads.py
Đồng bộ tải trọng Phần ngầm & Tầng 1 (Sàn Tầng 1 cốt ±0.000, Tường xây Tầng 1 trên
Đà kiềng/Giằng móng, Trọng lượng bản thân Cổ móng – GM – ĐK theo substructure_v2)
và sinh payload Dirty Check cho Bước 2 (2. Tải Trọng).
"""

from __future__ import annotations

import inspect
from typing import (
    Any,
    Callable,
    Dict,
    List,
    Optional,
)

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config.load_standards import LIVE_LOAD_PRESETS
from core.loads.dead_live_load import (
    SlabLayer,
    calc_slab_loads,
    calc_wall_line_load,
    resolve_finishing_layers_for_preset,
)
from models.project_model import (
    WALL_BRICK_TYPES,
    ProjectInfo,
    make_column_axis_id,
)
from models.substructure_model import (
    get_or_sync_substructure_config,
    resolve_substructure_beams,
    sync_foundation_depth_with_neck,
)
from ui.components.p1_ground_slab import (
    GROUND_SLAB_SYSTEM_OPTIONS,
    get_or_sync_ground_slab,
)


def _cum_coords(spans: List[float]) -> List[float]:
    coords = [0.0]
    acc = 0.0
    for s in spans:
        acc += float(s)
        coords.append(round(acc, 6))
    return coords


def resolve_substructure_for_project(info: ProjectInfo):
    """Gọi resolve_substructure_beams chuẩn hóa theo chữ ký hàm và đúng H_cổ của dự án."""
    neck_h = sync_foundation_depth_with_neck(info)
    sub_cfg = get_or_sync_substructure_config(info)
    sig = inspect.signature(resolve_substructure_beams)
    params = list(sig.parameters.keys())
    if len(params) >= 2:
        return resolve_substructure_beams(sub_cfg, **{params[1]: neck_h})
    if len(params) == 1 and params[0] in ("info", "project_info", "project"):
        return resolve_substructure_beams(info)
    return resolve_substructure_beams(sub_cfg)


def _nearest_grid_axis_id(info: ProjectInfo, x_m: float, y_m: float) -> str:
    """Ánh xạ tọa độ thực (x, y) về đúng mã trục cột make_column_axis_id(xl, yl)."""
    xs = _cum_coords(list(info.grid.x_spans_m))
    ys = _cum_coords(list(info.grid.y_spans_m))
    ix = min(range(len(xs)), key=lambda i: abs(xs[i] - float(x_m)))
    iy = min(range(len(ys)), key=lambda i: abs(ys[i] - float(y_m)))
    return make_column_axis_id(info.grid.x_labels[ix], info.grid.y_labels[iy])


def _get_datum_wall_support_segments(info: ProjectInfo) -> List[Dict[str, Any]]:
    """
    Danh sách các đoạn dầm nằm tại cốt ±0.000 có khả năng đỡ tường xây Tầng 1:
    - Nếu H_cổ > 0: chỉ các đoạn Đà kiềng (active_plinth_beams) ở cốt ±0.000.
    - Nếu H_cổ = 0: hợp của active_plinth_beams + active_tie_beams (đã tự khử trùng).
    """
    resolved = resolve_substructure_for_project(info)
    segs: List[Dict[str, Any]] = []
    for pb in resolved.active_plinth_beams:
        segs.append(
            {
                "seg_key": f"DK:{pb.segment_id}",
                "beam_name": pb.name,
                "kind": "Đà kiềng",
                "node_start": pb.node_start,
                "node_end": pb.node_end,
                "axis_dir": str(pb.axis_dir).upper(),
                "axis_line": str(pb.axis_line),
                "x1_m": float(pb.x1_m),
                "y1_m": float(pb.y1_m),
                "x2_m": float(pb.x2_m),
                "y2_m": float(pb.y2_m),
                "length_m": float(pb.length_m),
                "b_mm": int(pb.b_mm),
                "h_mm": int(pb.h_mm),
            }
        )
    if resolved.same_elevation:
        for tb in resolved.active_tie_beams:
            segs.append(
                {
                    "seg_key": f"GM:{tb.pair_id}",
                    "beam_name": tb.name,
                    "kind": "Giằng móng (±0.00)",
                    "node_start": tb.node_start,
                    "node_end": tb.node_end,
                    "axis_dir": str(tb.axis_dir).upper(),
                    "axis_line": str(tb.axis_line),
                    "x1_m": float(tb.x1_m),
                    "y1_m": float(tb.y1_m),
                    "x2_m": float(tb.x2_m),
                    "y2_m": float(tb.y2_m),
                    "length_m": float(tb.length_m),
                    "b_mm": int(tb.b_mm),
                    "h_mm": int(tb.h_mm),
                }
            )
    return segs


def _is_perimeter_segment(info: ProjectInfo, seg: Dict[str, Any]) -> bool:
    axis_dir = seg["axis_dir"]
    axis_line = seg["axis_line"]
    if axis_dir == "X":
        return axis_line in (str(info.grid.y_labels[0]), str(info.grid.y_labels[-1]))
    return axis_line in (str(info.grid.x_labels[0]), str(info.grid.x_labels[-1]))


def _default_t1_wall_height_m(info: ProjectInfo, seg: Dict[str, Any]) -> float:
    """Chiều cao tường Tầng 1 mặc định = H_Tầng1 - h_dầm_T2 (cùng trục)."""
    if not info.stories:
        return 3.2
    st0 = info.stories[0]
    h_story = float(st0.height_m)
    h_bm_mm = int(getattr(info.preliminary, "main_beam_h_mm", 400) or 400)
    # Tìm dầm tương ứng ở tầng 1 (đỉnh T1 = Sàn T2) nếu có
    for bm in getattr(st0, "beams", []) or []:
        if not bm.active:
            continue
        bm_id = str(getattr(bm, "beam_id", "") or "").upper()
        bm_dir = str(getattr(bm, "direction", "") or getattr(bm, "orientation", "") or "").upper()
        bm_ax = str(getattr(bm, "axis_label", "") or "")
        match_by_id = bm_id.startswith(f"B{seg['axis_dir']}-{seg['axis_line'].upper()}-")
        match_by_attr = (bm_dir == seg["axis_dir"] and bm_ax == seg["axis_line"])
        if match_by_id or match_by_attr:
            h_bm_mm = int(bm.h_mm)
            break
    return round(max(0.5, h_story - h_bm_mm / 1000.0), 2)


def get_or_sync_ground_wall_configs(info: ProjectInfo) -> Dict[str, Dict[str, Any]]:
    """
    Đọc/đồng bộ cấu hình tường xây Tầng 1 trên Đà kiềng / Giằng móng cốt ±0.000.
    Lưu tại info.soil.foundation_layout["substructure_v2_walls"].
    Mặc định thickness_mm = 0 nếu chưa thiết lập để tương thích 100% với dự án & test cũ;
    người dùng có thể bấm 1 nút '⚡ Áp mẫu chuẩn T1 (Biên 200 / Trong 100)' hoặc nhập từng đoạn.
    """
    soil = getattr(info, "soil", None)
    if soil is not None and not isinstance(getattr(soil, "foundation_layout", None), dict):
        soil.foundation_layout = {}
    lay = soil.foundation_layout if soil is not None else {}
    raw = lay.get("substructure_v2_walls")
    if not isinstance(raw, dict):
        raw = {}

    segs = _get_datum_wall_support_segments(info)
    synced: Dict[str, Dict[str, Any]] = {}
    for seg in segs:
        sk = seg["seg_key"]
        old = raw.get(sk) if isinstance(raw.get(sk), dict) else {}
        synced[sk] = {
            "thickness_mm": int(old.get("thickness_mm", 0) or 0),
            "opening_ratio": float(old.get("opening_ratio", 0.0) or 0.0),
            "brick_type": str(old.get("brick_type", WALL_BRICK_TYPES[0]))
            if str(old.get("brick_type", "")) in WALL_BRICK_TYPES
            else WALL_BRICK_TYPES[0],
            "custom_height_m": float(old.get("custom_height_m", 0.0) or 0.0),
        }

    if soil is not None:
        lay["substructure_v2_walls"] = synced
    return synced


def apply_default_t1_wall_preset(info: ProjectInfo, clear_all: bool = False) -> None:
    """Áp mẫu chuẩn tường Tầng 1 (Biên dọc/hậu 200mm, mặt tiền 200mm trừ cửa 40%, trong 100mm) hoặc xóa sạch."""
    segs = _get_datum_wall_support_segments(info)
    soil = getattr(info, "soil", None)
    if soil is not None and not isinstance(getattr(soil, "foundation_layout", None), dict):
        soil.foundation_layout = {}
    lay = soil.foundation_layout if soil is not None else {}
    new_map: Dict[str, Dict[str, Any]] = {}
    front_y = str(info.grid.y_labels[0])
    for seg in segs:
        sk = seg["seg_key"]
        if clear_all:
            new_map[sk] = {
                "thickness_mm": 0,
                "opening_ratio": 0.0,
                "brick_type": WALL_BRICK_TYPES[0],
                "custom_height_m": 0.0,
            }
        else:
            is_perim = _is_perimeter_segment(info, seg)
            is_front = (seg["axis_dir"] == "X" and seg["axis_line"] == front_y)
            new_map[sk] = {
                "thickness_mm": 200 if is_perim else 100,
                "opening_ratio": 0.40 if is_front else (0.10 if not is_perim else 0.0),
                "brick_type": WALL_BRICK_TYPES[0],
                "custom_height_m": 0.0,
            }
    if soil is not None:
        lay["substructure_v2_walls"] = new_map


def get_ground_slab_bay_load_cfg(info: ProjectInfo, bay_key: str) -> Dict[str, Any]:
    """Lấy cấu hình tải của 1 ô Sàn Tầng 1 từ ground_floor_slab['bay_loads']."""
    gcfg = get_or_sync_ground_slab(info)
    bl = gcfg.get("bay_loads")
    if not isinstance(bl, dict):
        bl = {}
        gcfg["bay_loads"] = bl
    raw = bl.get(bay_key)
    if not isinstance(raw, dict):
        raw = {}
    return {
        "finishing_preset": str(raw.get("finishing_preset", "Mặc định") or "Mặc định"),
        "usage_code": str(raw.get("usage_code", "") or ""),
        "qk_override_kN_m2": float(raw.get("qk_override_kN_m2", -1.0) if raw.get("qk_override_kN_m2") is not None else -1.0),
        "extra_dead_kN_m2": max(0.0, float(raw.get("extra_dead_kN_m2", 0.0) or 0.0)),
        "partition_equiv_kN_m2": max(0.0, float(raw.get("partition_equiv_kN_m2", 0.0) or 0.0)),
    }


def is_ground_slab_structural(info: ProjectInfo) -> bool:
    """True nếu Sàn Tầng 1 được khai báo là 'Sàn BTCT trên đà kiềng (chịu lực)'."""
    gcfg = get_or_sync_ground_slab(info)
    return str(gcfg.get("system", "")) == GROUND_SLAB_SYSTEM_OPTIONS[0]


def compute_substructure_nodal_loads(
    info: ProjectInfo,
    finishing_layers: Optional[List[SlabLayer]],
    gamma_n: float = 1.0,
) -> Dict[str, Any]:
    """
    Tính chính xác tải trọng Phần ngầm & Tầng 1 truyền trực tiếp về các nút chân cột (axis_id):
    1. Trọng lượng bản thân Cổ móng (theo đúng H_cổ & tiết diện cột T1).
    2. Trọng lượng bản thân Giằng móng (active_tie_beams) & Đà kiềng (active_plinth_beams)
       đã khử trùng theo H_cổ từ resolve_substructure_beams().
    3. Tải Tường xây Tầng 1 trên các đoạn cốt ±0.000 (substructure_v2_walls, hoặc fallback
       tie_beam_wall_load_kN_m nếu chưa khai báo chi tiết).
    4. Tải Sàn Tầng 1 (chỉ cộng vào nút móng khi hệ sàn là 'Sàn BTCT trên đà kiềng chịu lực'
       VÀ người dùng đã kích hoạt tính tải sàn T1 truyền vào đà kiềng).
    """
    from core.loads.dead_live_load import get_default_finishing_layers

    layers = finishing_layers if finishing_layers is not None else get_default_finishing_layers()
    resolved = resolve_substructure_for_project(info)
    neck_h_m = float(resolved.neck_column_height_m)

    x_labels = list(info.grid.x_labels)
    y_labels = list(info.grid.y_labels)
    all_axes = [make_column_axis_id(xl, yl) for xl in x_labels for yl in y_labels]

    neck_sw_std: Dict[str, float] = {ax: 0.0 for ax in all_axes}
    neck_sw_des: Dict[str, float] = {ax: 0.0 for ax in all_axes}
    t1_wall_std: Dict[str, float] = {ax: 0.0 for ax in all_axes}
    t1_wall_des: Dict[str, float] = {ax: 0.0 for ax in all_axes}
    slab1_dead_std: Dict[str, float] = {ax: 0.0 for ax in all_axes}
    slab1_dead_des: Dict[str, float] = {ax: 0.0 for ax in all_axes}
    slab1_live_std: Dict[str, float] = {ax: 0.0 for ax in all_axes}
    slab1_live_des: Dict[str, float] = {ax: 0.0 for ax in all_axes}

    # 1. Trọng lượng bản thân Cột tầng hầm + Vách chắn biên (nếu bật hầm) HOẶC Cổ móng (khi H_cổ > 0)
    bm_gl = getattr(info, "basement", None)
    has_bm_gl = bool(bm_gl is not None and getattr(bm_gl, "enabled", False))
    if has_bm_gl:
        ch_bm_gl = max(1.80, float(getattr(bm_gl, "clear_height_m", 2.40) or 2.40))
        tw_bm_gl = max(0.20, float(getattr(bm_gl, "wall_thick_mm", 250) or 250) / 1000.0)
        for ax in all_axes:
            if hasattr(info, "is_column_active") and not info.is_column_active(ax, story_index=-1):
                continue
            cb0, ch0 = info.get_basement_column_section_mm(ax)
            cm_std = (cb0 / 1000.0) * (ch0 / 1000.0) * 25.0 * ch_bm_gl
            neck_sw_std[ax] += cm_std
            neck_sw_des[ax] += cm_std * 1.1 * gamma_n
        # Phân bổ trọng lượng vách chắn đất BTCT 4 biên xuống các cột biên tương ứng
        xs_gl = list(info.grid.x_coords_m)
        ys_gl = list(info.grid.y_coords_m)
        w_line_std = tw_bm_gl * ch_bm_gl * 25.0
        for ix_b, lx_b in enumerate(info.grid.x_spans_m):
            for y_end_i in (0, len(y_labels) - 1):
                ax1 = make_column_axis_id(x_labels[ix_b], y_labels[y_end_i])
                ax2 = make_column_axis_id(x_labels[ix_b + 1], y_labels[y_end_i])
                p_seg = w_line_std * float(lx_b)
                for ax_e in (ax1, ax2):
                    if ax_e in neck_sw_std:
                        neck_sw_std[ax_e] += 0.5 * p_seg
                        neck_sw_des[ax_e] += 0.5 * p_seg * 1.1 * gamma_n
        for iy_b, ly_b in enumerate(info.grid.y_spans_m):
            for x_end_i in (0, len(x_labels) - 1):
                ax1 = make_column_axis_id(x_labels[x_end_i], y_labels[iy_b])
                ax2 = make_column_axis_id(x_labels[x_end_i], y_labels[iy_b + 1])
                p_seg = w_line_std * float(ly_b)
                for ax_e in (ax1, ax2):
                    if ax_e in neck_sw_std:
                        neck_sw_std[ax_e] += 0.5 * p_seg
                        neck_sw_des[ax_e] += 0.5 * p_seg * 1.1 * gamma_n
        # 1b. Tự trọng đoạn giếng thang máy đi qua tầng hầm (khi bật đồng thời Hầm + Thang máy từ tầng 1)
        ev_gl = getattr(info, "elevator", None)
        if ev_gl is not None and bool(getattr(ev_gl, "enabled", False)) and int(getattr(ev_gl, "start_story_index", 0) or 0) == 0:
            ev_ix, ev_iy = info.get_elevator_bay() if hasattr(info, "get_elevator_bay") else (0, 0)
            ev_w = max(1.0, float(getattr(ev_gl, "shaft_w_m", 1.6) or 1.6))
            ev_l = max(1.0, float(getattr(ev_gl, "shaft_l_m", 1.6) or 1.6))
            ev_perim = 2.0 * (ev_w + ev_l)
            if str(getattr(ev_gl, "shaft_type", "khung_btct")) == "vach_btct":
                ev_tw = max(0.14, float(getattr(ev_gl, "wall_thick_mm", 180) or 180) / 1000.0)
                g_ev_bm_std = (ev_perim * ch_bm_gl * ev_tw * 0.80) * 25.0
            else:
                ev_bc = max(0.18, float(getattr(ev_gl, "col_size_mm", 200) or 200) / 1000.0)
                g_ev_bm_std = (4.0 * (ev_bc ** 2) * ch_bm_gl + 2.0 * ev_perim * ev_bc * 0.20) * 25.0 + (ev_perim * ch_bm_gl * 0.72 * 0.11 * 18.0)
            if 0 <= ev_ix < len(x_labels) - 1 and 0 <= ev_iy < len(y_labels) - 1:
                ev_corners = [
                    make_column_axis_id(x_labels[ev_ix], y_labels[ev_iy]),
                    make_column_axis_id(x_labels[ev_ix + 1], y_labels[ev_iy]),
                    make_column_axis_id(x_labels[ev_ix], y_labels[ev_iy + 1]),
                    make_column_axis_id(x_labels[ev_ix + 1], y_labels[ev_iy + 1]),
                ]
                for ax_ev in ev_corners:
                    if ax_ev in neck_sw_std:
                        neck_sw_std[ax_ev] += 0.25 * g_ev_bm_std
                        neck_sw_des[ax_ev] += 0.25 * g_ev_bm_std * 1.1 * gamma_n
    elif neck_h_m > 1e-4 and info.stories:
        st0 = info.stories[0]
        for ax in all_axes:
            if hasattr(info, "is_column_active") and not info.is_column_active(ax, story_index=0):
                continue
            cb0, ch0 = info.get_column_section_mm(st0, ax)
            cm_std = (cb0 / 1000.0) * (ch0 / 1000.0) * 25.0 * neck_h_m
            neck_sw_std[ax] += cm_std
            neck_sw_des[ax] += cm_std * 1.1 * gamma_n

    # 2. Trọng lượng bản thân Giằng móng (active_tie_beams) + Đà kiềng (active_plinth_beams)
    for tb in resolved.active_tie_beams:
        w_std = (float(tb.b_mm) / 1000.0) * (float(tb.h_mm) / 1000.0) * 25.0 * float(tb.length_m)
        ax1 = _nearest_grid_axis_id(info, tb.x1_m, tb.y1_m)
        ax2 = _nearest_grid_axis_id(info, tb.x2_m, tb.y2_m)
        for ax in (ax1, ax2):
            if ax in neck_sw_std:
                neck_sw_std[ax] += 0.5 * w_std
                neck_sw_des[ax] += 0.5 * w_std * 1.1 * gamma_n

    for pb in resolved.active_plinth_beams:
        w_std = (float(pb.b_mm) / 1000.0) * (float(pb.h_mm) / 1000.0) * 25.0 * float(pb.length_m)
        ax1 = _nearest_grid_axis_id(info, pb.x1_m, pb.y1_m)
        ax2 = _nearest_grid_axis_id(info, pb.x2_m, pb.y2_m)
        for ax in (ax1, ax2):
            if ax in neck_sw_std:
                neck_sw_std[ax] += 0.5 * w_std
                neck_sw_des[ax] += 0.5 * w_std * 1.1 * gamma_n

    # 3. Tường xây Tầng 1 trên Đà kiềng / Giằng móng cốt ±0.000
    datum_segs = _get_datum_wall_support_segments(info)
    soil_lay = getattr(info.soil, "foundation_layout", None) or {}
    has_v2_walls = isinstance(soil_lay.get("substructure_v2_walls"), dict) and any(
        int((v or {}).get("thickness_mm", 0) or 0) > 0 for v in soil_lay["substructure_v2_walls"].values()
    )

    if has_v2_walls:
        w_cfgs = get_or_sync_ground_wall_configs(info)
        for seg in datum_segs:
            wc = w_cfgs.get(seg["seg_key"], {})
            th = int(wc.get("thickness_mm", 0) or 0)
            if th <= 0:
                continue
            cust_h = float(wc.get("custom_height_m", 0.0) or 0.0)
            eff_h = cust_h if cust_h > 0.05 else _default_t1_wall_height_m(info, seg)
            wl = calc_wall_line_load(
                eff_h,
                th,
                brick_type=str(wc.get("brick_type", WALL_BRICK_TYPES[0])),
                opening_ratio=float(wc.get("opening_ratio", 0.0) or 0.0),
            )
            p_std = float(wl["gk_kN_m"]) * float(seg["length_m"])
            p_des = float(wl["gd_kN_m"]) * float(seg["length_m"]) * gamma_n
            ax1 = _nearest_grid_axis_id(info, seg["x1_m"], seg["y1_m"])
            ax2 = _nearest_grid_axis_id(info, seg["x2_m"], seg["y2_m"])
            for ax in (ax1, ax2):
                if ax in t1_wall_std:
                    t1_wall_std[ax] += 0.5 * p_std
                    t1_wall_des[ax] += 0.5 * p_des
    else:
        # Fallback tương thích ngược nếu dự án cũ có khai báo tie_beam_wall_load_kN_m
        legacy_w_std = max(0.0, float(getattr(info.soil, "tie_beam_wall_load_kN_m", 0.0) or 0.0))
        if legacy_w_std > 1e-6 and bool(getattr(info.soil, "tie_beam_enabled", True)):
            for seg in datum_segs:
                p_std = legacy_w_std * float(seg["length_m"])
                p_des = p_std * 1.1 * gamma_n
                ax1 = _nearest_grid_axis_id(info, seg["x1_m"], seg["y1_m"])
                ax2 = _nearest_grid_axis_id(info, seg["x2_m"], seg["y2_m"])
                for ax in (ax1, ax2):
                    if ax in t1_wall_std:
                        t1_wall_std[ax] += 0.5 * p_std
                        t1_wall_des[ax] += 0.5 * p_des

    # 4. Sàn Tầng 1 chịu lực (chỉ cộng tải xuống Đà kiềng/Móng nếu người dùng chọn hệ 'Sàn BTCT trên đà kiềng')
    gcfg = get_or_sync_ground_slab(info)
    slab1_structural = (is_ground_slab_structural(info) or has_bm_gl) and bool(gcfg.get("transfer_to_foundation", True))
    if slab1_structural and info.stories:
        st0_usage = info.stories[0].usage
        bay_modes = gcfg.get("bay_modes") or {}
        bay_hs = gcfg.get("bay_thickness_mm") or {}
        for ix, lx in enumerate(info.grid.x_spans_m):
            for iy, ly in enumerate(info.grid.y_spans_m):
                bk = f"{ix}-{iy}"
                md = str(bay_modes.get(bk, "Sàn chính"))
                if md == "Trống":
                    continue
                hs_mm = int(bay_hs.get(bk, gcfg.get("default_h_mm", 100)) or 100)
                bl_cfg = get_ground_slab_bay_load_cfg(info, bk)
                p_ly = resolve_finishing_layers_for_preset(
                    bl_cfg["finishing_preset"], info.finishing_presets, layers
                )
                eff_u = bl_cfg["usage_code"] if bl_cfg["usage_code"] else st0_usage
                qk_ov = bl_cfg["qk_override_kN_m2"] if bl_cfg["qk_override_kN_m2"] >= 0 else None
                sl = calc_slab_loads(
                    hs_mm,
                    eff_u,
                    p_ly,
                    bl_cfg["partition_equiv_kN_m2"],
                    bl_cfg["extra_dead_kN_m2"],
                    qk_ov,
                )
                area = float(lx) * float(ly)
                g_std = float(sl["total_gk"]) * area
                g_des = float(sl["total_gd"]) * area * gamma_n
                q_std = float(sl["qk"]) * area
                q_des = float(sl["qd"]) * area * gamma_n
                corners = [
                    make_column_axis_id(x_labels[ix], y_labels[iy]),
                    make_column_axis_id(x_labels[ix + 1], y_labels[iy]),
                    make_column_axis_id(x_labels[ix], y_labels[iy + 1]),
                    make_column_axis_id(x_labels[ix + 1], y_labels[iy + 1]),
                ]
                for ax in corners:
                    if ax in slab1_dead_std:
                        slab1_dead_std[ax] += 0.25 * g_std
                        slab1_dead_des[ax] += 0.25 * g_des
                        slab1_live_std[ax] += 0.25 * q_std
                        slab1_live_des[ax] += 0.25 * q_des

    return {
        "neck_h_m": neck_h_m,
        "same_elevation": bool(resolved.same_elevation),
        "n_tie_beams": len(resolved.active_tie_beams),
        "n_plinth_beams": len(resolved.active_plinth_beams),
        "slab1_structural": slab1_structural,
        "has_v2_walls": has_v2_walls,
        "neck_sw_std": neck_sw_std,
        "neck_sw_des": neck_sw_des,
        "t1_wall_std": t1_wall_std,
        "t1_wall_des": t1_wall_des,
        "slab1_dead_std": slab1_dead_std,
        "slab1_dead_des": slab1_dead_des,
        "slab1_live_std": slab1_live_std,
        "slab1_live_des": slab1_live_des,
        "tot_neck_sw_std": sum(neck_sw_std.values()),
        "tot_neck_sw_des": sum(neck_sw_des.values()),
        "tot_t1_wall_std": sum(t1_wall_std.values()),
        "tot_t1_wall_des": sum(t1_wall_des.values()),
        "tot_slab1_dead_std": sum(slab1_dead_std.values()),
        "tot_slab1_dead_des": sum(slab1_dead_des.values()),
        "tot_slab1_live_std": sum(slab1_live_std.values()),
        "tot_slab1_live_des": sum(slab1_live_des.values()),
    }


def render_ground_slab_loads_editor(
    info: ProjectInfo,
    ver: int,
    layers: List[SlabLayer],
    preset_opts: List[str],
    on_change: Callable[[], None],
) -> None:
    """Giao diện gán Preset hoàn thiện & hoạt tải từng ô cho Sàn Tầng 1 (cốt ±0.000)."""
    gcfg = get_or_sync_ground_slab(info)
    sys_name = str(gcfg.get("system", GROUND_SLAB_SYSTEM_OPTIONS[0]))
    is_struct = is_ground_slab_structural(info)
    g_rev = int(st.session_state.get("p2_gslab_rev", 0))

    if is_struct:
        st.success(
            f"🏗️ **Hệ Sàn Tầng 1 (đồng bộ từ Bước 1):** `{sys_name}` — "
            "Tải trọng Sàn Tầng 1 sẽ tự động truyền xuống hệ **Đà kiềng & Nền móng**."
        )
        cur_tf = bool(gcfg.get("transfer_to_foundation", True))
        new_tf = st.checkbox(
            "☑️ Truyền tải trọng Sàn Tầng 1 xuống Đà kiềng & Móng trong Sơ đồ truyền tải",
            value=cur_tf,
            key=f"p2_gslab_tf_{ver}", help="Bật để truyền tải trọng sàn BTCT tầng 1 xuống đà kiềng & móng trong sơ đồ truyền tải 4 cấp và FEM (tắt nếu nền trệt đặt trên đất)."
        )
        if new_tf != cur_tf:
            gcfg["transfer_to_foundation"] = new_tf
            on_change()
            st.rerun()
    else:
        st.info(
            f"📌 **Hệ Sàn Tầng 1 (đồng bộ từ Bước 1):** `{sys_name}` — "
            "Sàn tựa trực tiếp lên nền đất đầm chặt (**0 kN** truyền vào khung/cọc). "
            "*(Muốn đổi sang sàn chịu lực kê đà kiềng, chỉnh tại Bước 1 → Tab Sàn → Sàn Tầng 1).*"
        )

    c_b1, c_b2, c_b3 = st.columns([1.4, 1.0, 1.0])
    with c_b1:
        bulk_p = st.selectbox("✍️ Áp nhanh Preset cho Sàn Tầng 1:", preset_opts, key=f"p2_gslab_bulkp_{ver}", help="Áp dụng nhanh bộ lớp hoàn thiện sàn tiêu chuẩn (Phòng ở, WC chống thấm, Ban công, Mái lát gạch...) cho toàn bộ ô sàn tầng đang chọn.")
    with c_b2:
        st.write("")
        if st.button("⚡ Áp cả Sàn T1", width="stretch", key=f"p2_gslab_bulkbtn_{ver}", help='Thực hiện thao tác: Áp cả Sàn T1.'):
            bl = gcfg.setdefault("bay_loads", {})
            for ix in range(len(info.grid.x_spans_m)):
                for iy in range(len(info.grid.y_spans_m)):
                    bk = f"{ix}-{iy}"
                    if str((gcfg.get("bay_modes") or {}).get(bk, "Sàn chính")) == "Trống":
                        continue
                    cur = get_ground_slab_bay_load_cfg(info, bk)
                    cur["finishing_preset"] = bulk_p
                    bl[bk] = cur
            on_change()
            st.session_state["p2_gslab_rev"] = g_rev + 1
            st.rerun()
    with c_b3:
        st.write("")
        if st.button("🔄 Đặt lại Sàn T1", width="stretch", key=f"p2_gslab_rstbtn_{ver}", help='Thực hiện thao tác: Đặt lại Sàn T1.'):
            gcfg["bay_loads"] = {}
            on_change()
            st.session_state["p2_gslab_rev"] = g_rev + 1
            st.rerun()

    usage_opts = ["(Kế thừa Tầng 1)"] + list(LIVE_LOAD_PRESETS.keys())
    st0_usage = info.stories[0].usage if info.stories else "A1_NHA_O"
    bay_modes = gcfg.get("bay_modes") or {}
    bay_hs = gcfg.get("bay_thickness_mm") or {}

    rows = []
    row_keys: List[str] = []
    for ix, lx in enumerate(info.grid.x_spans_m):
        for iy, ly in enumerate(info.grid.y_spans_m):
            bk = f"{ix}-{iy}"
            md = str(bay_modes.get(bk, "Sàn chính"))
            if md == "Trống":
                continue
            hs_mm = int(bay_hs.get(bk, gcfg.get("default_h_mm", 100)) or 100)
            cfg = get_ground_slab_bay_load_cfg(info, bk)
            p_layers = resolve_finishing_layers_for_preset(cfg["finishing_preset"], info.finishing_presets, layers)
            eff_u = cfg["usage_code"] if cfg["usage_code"] else st0_usage
            qk_ov = cfg["qk_override_kN_m2"] if cfg["qk_override_kN_m2"] >= 0 else None
            sl = calc_slab_loads(hs_mm, eff_u, p_layers, cfg["partition_equiv_kN_m2"], cfg["extra_dead_kN_m2"], qk_ov)
            pos_lbl = f"({info.grid.x_labels[ix]}–{info.grid.x_labels[ix + 1]})×({info.grid.y_labels[iy]}–{info.grid.y_labels[iy + 1]})"
            row_keys.append(bk)
            rows.append(
                {
                    "🤖 Mã ô": bk,
                    "🤖 Vị trí / Loại": f"{pos_lbl} • {md} ({lx:.1f}×{ly:.1f}m)",
                    "🤖 h (mm)": hs_mm,
                    "✍️ Preset hoàn thiện": cfg["finishing_preset"] if cfg["finishing_preset"] in preset_opts else "Mặc định",
                    "✍️ Công năng riêng": cfg["usage_code"] if cfg["usage_code"] in usage_opts else "(Kế thừa Tầng 1)",
                    "✍️ Ghi đè qk (-1=Tự)": float(cfg["qk_override_kN_m2"]),
                    "✍️ Tĩnh tải thêm": float(cfg["extra_dead_kN_m2"]),
                    "✍️ Tường ngăn q.đổi": float(cfg["partition_equiv_kN_m2"]),
                    "🤖 gd / qd (kN/m²)": f"{sl['total_gd']:.2f} / {sl['qd']:.2f}",
                    "🤖 Tổng tt (kN/m²)": round(sl["total_gd"] + sl["qd"], 2),
                }
            )

    if not rows:
        st.info("Sàn Tầng 1 hiện chưa có ô sàn nào đang bật.")
        return

    ed = st.data_editor(
        pd.DataFrame(rows),
        width="stretch",
        hide_index=True,
        disabled=["🤖 Mã ô", "🤖 Vị trí / Loại", "🤖 h (mm)", "🤖 gd / qd (kN/m²)", "🤖 Tổng tt (kN/m²)"],
        column_config={
            "✍️ Preset hoàn thiện": st.column_config.SelectboxColumn(options=preset_opts),
            "✍️ Công năng riêng": st.column_config.SelectboxColumn(options=usage_opts),
            "✍️ Ghi đè qk (-1=Tự)": st.column_config.NumberColumn(min_value=-1.0, max_value=15.0, step=0.5),
            "✍️ Tĩnh tải thêm": st.column_config.NumberColumn(min_value=0.0, max_value=15.0, step=0.2),
            "✍️ Tường ngăn q.đổi": st.column_config.NumberColumn(min_value=0.0, max_value=8.0, step=0.2),
        },
        key=f"p2_gslab_ed_{ver}_{g_rev}",
    )

    changed = False
    bl_store = gcfg.setdefault("bay_loads", {})
    for idx_r, (_, r) in enumerate(ed.iterrows()):
        bk = row_keys[idx_r]
        raw_u = str(r["✍️ Công năng riêng"])
        new_item = {
            "finishing_preset": str(r["✍️ Preset hoàn thiện"]),
            "usage_code": "" if raw_u == "(Kế thừa Tầng 1)" else raw_u,
            "qk_override_kN_m2": float(r["✍️ Ghi đè qk (-1=Tự)"]),
            "extra_dead_kN_m2": max(0.0, float(r["✍️ Tĩnh tải thêm"])),
            "partition_equiv_kN_m2": max(0.0, float(r["✍️ Tường ngăn q.đổi"])),
        }
        old_item = get_ground_slab_bay_load_cfg(info, bk)
        if new_item != old_item:
            bl_store[bk] = new_item
            changed = True
    if changed:
        on_change()
        st.rerun()


def _plot_ground_walls_plan_2d(
    info: ProjectInfo,
    segs: List[Dict[str, Any]],
    w_cfgs: Dict[str, Dict[str, Any]],
    hl_keys: set,
    dark_bg: bool = True,
    height: int = 520,
) -> go.Figure:
    """Vẽ mặt bằng 2D tường xây Tầng 1 đặt trên Đà kiềng / Giằng móng cốt ±0.000."""
    xs = _cum_coords(list(info.grid.x_spans_m))
    ys = _cum_coords(list(info.grid.y_spans_m))
    max_x = xs[-1] if xs else 4.5
    max_y = ys[-1] if ys else 15.0

    bg = "#0B1120" if dark_bg else "#FFFFFF"
    fg = "#F1F5F9" if dark_bg else "#0F172A"
    grid_c = "rgba(148,163,184,0.28)" if dark_bg else "rgba(71,85,105,0.28)"
    beam_c = "#475569" if dark_bg else "#94A3B8"

    fig = go.Figure()

    # Lưới trục mờ
    for x, xl in zip(xs, info.grid.x_labels):
        fig.add_trace(
            go.Scatter(
                x=[x, x], y=[-0.5, max_y + 0.5], mode="lines",
                line=dict(color=grid_c, width=1, dash="dashdot"),
                hoverinfo="skip", showlegend=False,
            )
        )
        fig.add_annotation(x=x, y=-0.72, text=f"<b>{xl}</b>", showarrow=False, font=dict(color=fg, size=11))
    for y, yl in zip(ys, info.grid.y_labels):
        fig.add_trace(
            go.Scatter(
                x=[-0.5, max_x + 0.5], y=[y, y], mode="lines",
                line=dict(color=grid_c, width=1, dash="dashdot"),
                hoverinfo="skip", showlegend=False,
            )
        )
        fig.add_annotation(x=-0.72, y=y, text=f"<b>{yl}</b>", showarrow=False, font=dict(color=fg, size=11))

    # Vẽ từng đoạn ĐK/GM (viền đứt mảnh nếu không tường) & Tường Tầng 1 dạng SOLID ĐẶC theo bề dày thực
    import math as _m_gw

    for seg in segs:
        sk = seg["seg_key"]
        wc = w_cfgs.get(sk, {})
        th = int(wc.get("thickness_mm", 0) or 0)
        is_hl = sk in hl_keys
        x1, y1, x2, y2 = float(seg["x1_m"]), float(seg["y1_m"]), float(seg["x2_m"]), float(seg["y2_m"])
        xm, ym = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
        dx_s, dy_s = x2 - x1, y2 - y1
        L_s = _m_gw.hypot(dx_s, dy_s)

        eff_h = float(wc.get("custom_height_m", 0.0) or 0.0) or _default_t1_wall_height_m(info, seg)
        wl = (
            calc_wall_line_load(
                eff_h, th, brick_type=str(wc.get("brick_type", WALL_BRICK_TYPES[0])),
                opening_ratio=float(wc.get("opening_ratio", 0.0) or 0.0),
            )
            if th > 0
            else {"gd_kN_m": 0.0}
        )
        hov = (
            f"<b>{seg['beam_name']} ({seg['kind']})</b><br>"
            f"Nhịp: {seg['node_start']}–{seg['node_end']} (L={seg['length_m']:.2f}m)<br>"
            f"Tường T1 SOLID: {th} mm | H={eff_h:.2f}m | gd={wl['gd_kN_m']:.2f} kN/m"
        )
        if th > 0 and L_s > 1e-4:
            half_wt = max(0.085, (float(th) / 1000.0) * 0.65)
            nx_s, ny_s = -dy_s / L_s, dx_s / L_s
            px_s = [x1 + nx_s * half_wt, x2 + nx_s * half_wt, x2 - nx_s * half_wt, x1 - nx_s * half_wt, x1 + nx_s * half_wt]
            py_s = [y1 + ny_s * half_wt, y2 + ny_s * half_wt, y2 - ny_s * half_wt, y1 - ny_s * half_wt, y1 + ny_s * half_wt]
            if is_hl:
                fill_c = "rgba(244, 63, 94, 0.94)"
                line_c, lw = "#FFE4E6", 2.2
            elif th >= 200:
                fill_c = "rgba(239, 68, 68, 0.88)" if dark_bg else "rgba(185, 28, 28, 0.88)"
                line_c, lw = ("#FCA5A5" if dark_bg else "#7F1D1D"), 1.4
            else:
                fill_c = "rgba(14, 165, 233, 0.86)" if dark_bg else "rgba(2, 132, 199, 0.86)"
                line_c, lw = ("#BAE6FD" if dark_bg else "#075985"), 1.2
            fig.add_trace(
                go.Scatter(
                    x=px_s, y=py_s, mode="lines", fill="toself",
                    fillcolor=fill_c, line=dict(color=line_c, width=lw),
                    hovertemplate=hov + "<extra></extra>",
                    showlegend=False,
                )
            )
        else:
            fig.add_trace(
                go.Scatter(
                    x=[x1, x2], y=[y1, y2], mode="lines",
                    line=dict(color="#F43F5E" if is_hl else beam_c, width=3.0 if is_hl else 1.5, dash="dot"),
                    hovertemplate=hov + "<extra></extra>",
                    showlegend=False,
                )
            )
        if th > 0:
            lbl = f"T{th} ({wl['gd_kN_m']:.1f})"
            fig.add_annotation(
                x=xm, y=ym, text=lbl, showarrow=False,
                font=dict(size=10, color="#FFFFFF" if dark_bg else "#0F172A"),
                bgcolor="rgba(15,23,42,0.75)" if dark_bg else "rgba(255,255,255,0.85)",
                borderpad=2,
            )

    # Nút cột (chỉ hiển thị cột hoạt động Tầng 1)
    cx_pts: List[float] = []
    cy_pts: List[float] = []
    for _ix_c, _x_c in enumerate(xs):
        for _iy_c, _y_c in enumerate(ys):
            _ax_c = make_column_axis_id(info.grid.x_labels[_ix_c], info.grid.y_labels[_iy_c])
            if hasattr(info, "is_column_active") and not info.is_column_active(_ax_c, story_index=0):
                continue
            cx_pts.append(_x_c)
            cy_pts.append(_y_c)
    fig.add_trace(
        go.Scatter(
            x=cx_pts, y=cy_pts, mode="markers",
            marker=dict(symbol="square", size=9, color="#22D3EE" if dark_bg else "#0284C7", line=dict(color=fg, width=1)),
            hoverinfo="skip", showlegend=False,
        )
    )

    fig.update_layout(
        title=dict(
            text="<b>Mặt bằng Tường xây Tầng 1 trên Đà kiềng / GM (Cốt ±0.000)</b>",
            font=dict(size=13, color=fg), x=0.02,
        ),
        paper_bgcolor=bg,
        plot_bgcolor=bg,
        height=height,
        margin=dict(l=20, r=20, t=42, b=20),
        xaxis=dict(visible=False, scaleanchor="y", scaleratio=1, range=[-1.2, max_x + 1.0]),
        yaxis=dict(visible=False, range=[-1.2, max_y + 1.0]),
    )
    return fig


def render_ground_walls_editor(
    info: ProjectInfo,
    ver: int,
    on_change: Callable[[], None],
    plotly_cfg: Dict[str, Any],
) -> None:
    """Giao diện khai báo Tường xây Tầng 1 đặt trực tiếp lên Đà kiềng / Giằng móng cốt ±0.000."""
    wrev = int(st.session_state.get("p2_gwall_rev", 0))
    segs = _get_datum_wall_support_segments(info)
    w_cfgs = get_or_sync_ground_wall_configs(info)
    resolved = resolve_substructure_for_project(info)

    hl_key = f"p2_hl_gwalls_{ver}"
    if hl_key not in st.session_state:
        st.session_state[hl_key] = set()

    st.info(
        f"🧱 **Tường xây Tầng 1 đặt trên hệ dầm cốt ±0.000** (đồng bộ từ Bước 1 → Tab 5. Phần ngầm): "
        f"Hiện có **{len(segs)} đoạn** đỡ tường "
        f"({'Đà kiềng cốt ±0.000' if not resolved.same_elevation else 'Giằng móng + Đà kiềng đã khử trùng do H_cổ = 0'}). "
        "Tải tường Tầng 1 được truyền trực tiếp xuống Đà kiềng & Móng (không tính nhầm vào khung tầng trên)."
    )

    b1, b2, _ = st.columns([1.4, 1.1, 1.5])
    with b1:
        if st.button("⚡ Áp mẫu chuẩn T1 (Biên 200 / Trong 100)", width="stretch", key=f"p2_gw_preset_{ver}", help='Thực hiện thao tác: Áp mẫu chuẩn T1 (Biên 200 / Trong 100).'):
            apply_default_t1_wall_preset(info, clear_all=False)
            on_change()
            st.session_state["p2_gwall_rev"] = wrev + 1
            st.rerun()
    with b2:
        if st.button("🧹 Xóa hết tường T1", width="stretch", key=f"p2_gw_clear_{ver}", help='Thực hiện thao tác: Xóa hết tường T1 (kiểm tra lại thông số sau khi thay đổi).'):
            apply_default_t1_wall_preset(info, clear_all=True)
            on_change()
            st.session_state["p2_gwall_rev"] = wrev + 1
            st.rerun()

    if not segs:
        st.warning("Chưa có đoạn Đà kiềng hoặc Giằng móng nào ở cốt ±0.000. Hãy bật tại Bước 1 → Tab 5. Phần ngầm.")
        return

    edit_col, plot_col = st.columns([1.3, 1.0])
    cur_hl = st.session_state[hl_key]

    with edit_col:
        rows = []
        seg_keys: List[str] = []
        for seg in segs:
            sk = seg["seg_key"]
            wc = w_cfgs[sk]
            th = int(wc["thickness_mm"])
            cust_h = float(wc["custom_height_m"])
            eff_h = cust_h if cust_h > 0.05 else _default_t1_wall_height_m(info, seg)
            wl = (
                calc_wall_line_load(
                    eff_h, th, brick_type=str(wc["brick_type"]), opening_ratio=float(wc["opening_ratio"])
                )
                if th > 0
                else {"gd_kN_m": 0.0}
            )
            seg_keys.append(sk)
            rows.append(
                {
                    "✨ Soi": sk in cur_hl,
                    "🤖 Đoạn ĐK/GM": f"{seg['beam_name']} ({seg['node_start']}–{seg['node_end']})",
                    "🤖 Trục": f"{seg['axis_line']} ({seg['axis_dir']})",
                    "🤖 L (m)": round(seg["length_m"], 2),
                    "✍️ Dày (mm)": th,
                    "✍️ Cửa (%)": int(round(float(wc["opening_ratio"]) * 100)),
                    "✍️ Vật liệu": wc["brick_type"],
                    "✍️ H riêng (0=Tự)": cust_h,
                    "🤖 gd (kN/m)": round(float(wl["gd_kN_m"]), 2),
                }
            )

        ed_gw = st.data_editor(
            pd.DataFrame(rows),
            width="stretch",
            hide_index=True,
            disabled=["🤖 Đoạn ĐK/GM", "🤖 Trục", "🤖 L (m)", "🤖 gd (kN/m)"],
            column_config={
                "✨ Soi": st.column_config.CheckboxColumn(),
                "✍️ Dày (mm)": st.column_config.SelectboxColumn(options=[0, 100, 110, 150, 200, 220, 250]),
                "✍️ Cửa (%)": st.column_config.NumberColumn(min_value=0, max_value=80, step=5),
                "✍️ Vật liệu": st.column_config.SelectboxColumn(options=list(WALL_BRICK_TYPES)),
                "✍️ H riêng (0=Tự)": st.column_config.NumberColumn(min_value=0.0, max_value=6.0, step=0.1),
            },
            key=f"p2_gw_ed_{ver}_{wrev}",
        )

        new_hl = set()
        changed = False
        for idx_r, (_, r) in enumerate(ed_gw.iterrows()):
            sk = seg_keys[idx_r]
            if bool(r["✨ Soi"]):
                new_hl.add(sk)
            new_wc = {
                "thickness_mm": int(r["✍️ Dày (mm)"]),
                "opening_ratio": max(0.0, min(0.8, float(r["✍️ Cửa (%)"]) / 100.0)),
                "brick_type": str(r["✍️ Vật liệu"]),
                "custom_height_m": max(0.0, float(r["✍️ H riêng (0=Tự)"])),
            }
            if new_wc != w_cfgs[sk]:
                w_cfgs[sk] = new_wc
                changed = True

        if new_hl != cur_hl:
            st.session_state[hl_key] = new_hl
            if not changed:
                st.rerun()

        if changed:
            info.soil.foundation_layout["substructure_v2_walls"] = w_cfgs
            on_change()
            st.rerun()

    with plot_col:
        dark_bg = bool(st.session_state.get("plan_dark_bg", True))
        fig_gw = _plot_ground_walls_plan_2d(info, segs, w_cfgs, st.session_state[hl_key], dark_bg=dark_bg, height=500)
        st.plotly_chart(fig_gw, width="stretch", key=f"p2_gw_plot_{ver}_{wrev}", config=plotly_cfg)

        len_200 = sum(s["length_m"] for s in segs if int(w_cfgs[s["seg_key"]]["thickness_mm"]) >= 200)
        len_100 = sum(s["length_m"] for s in segs if 0 < int(w_cfgs[s["seg_key"]]["thickness_mm"]) < 200)
        st.caption(
            f"🤖 **Tổng tường Tầng 1 trên ĐK/GM:** Tường ≥200mm: **{len_200:.1f} m** • Tường 100–150mm: **{len_100:.1f} m**."
        )
    from ui.components.p2_load_guides_and_wind_viz import render_wall_load_guide

    render_wall_load_guide()


def build_step2_payload(info: ProjectInfo, layers: List[SlabLayer]) -> Dict[str, Any]:
    """Tạo payload ổn định cho Dirty Check SHA-256 của node 'step2'."""
    gcfg = get_or_sync_ground_slab(info)
    gwalls = get_or_sync_ground_wall_configs(info)
    resolved = resolve_substructure_for_project(info)

    return {
        "finishing_layers": [
            (l.name, float(l.thickness_mm), float(l.unit_weight_kN_m3), float(l.gamma_f))
            for l in layers
        ],
        "finishing_presets": info.finishing_presets or {},
        "use_live_load_reduction": bool(info.use_live_load_reduction),
        "balcony_railing_kN_m": round(float(getattr(info, "balcony_railing_kN_m", 0.0) or 0.0), 3),
        "wind_zone": str(info.wind_zone),
        "terrain_category": str(info.terrain_category),
        "importance_class": str(info.importance_class),
        "building_grade": str(getattr(info, "building_grade", "")),
        "wind_gust_factor": float(getattr(info, "wind_gf", 0.85) or 0.85),
        "wind_parapet_height_m": float(getattr(info, "parapet_height_m", 1.0) or 0.0),
        "wind_side_exposure": str(getattr(info, "wind_side_exposure", "")),
        "wind_neighbor_height_m": float(getattr(info, "wind_neighbor_height_m", 0.0) or 0.0),
        "wind_neighbor_left_height_m": round(float(getattr(info, "wind_neighbor_left_height_m", -1.0)), 3),
        "wind_neighbor_right_height_m": round(float(getattr(info, "wind_neighbor_right_height_m", -1.0)), 3),
        "wind_neighbor_one_side": str(getattr(info, "wind_neighbor_one_side", "left") or "left"),
        "seismic": {
            "enabled": bool(getattr(getattr(info, "seismic", None), "enabled", False)),
            "region_key": str(getattr(getattr(info, "seismic", None), "region_key", "")),
            "agR_g": round(float(getattr(getattr(info, "seismic", None), "agR_g", 0.0806) or 0.0), 5),
            "ground_type": str(getattr(getattr(info, "seismic", None), "ground_type", "C")),
            "importance_class_eq": str(getattr(getattr(info, "seismic", None), "importance_class_eq", "II")),
            "ductility_class": str(getattr(getattr(info, "seismic", None), "ductility_class", "DCM")),
            "behavior_factor_q": round(float(getattr(getattr(info, "seismic", None), "behavior_factor_q", 3.0) or 3.0), 3),
            "psi_2": round(float(getattr(getattr(info, "seismic", None), "psi_2", 0.30) or 0.30), 3),
            "phi_eq": round(float(getattr(getattr(info, "seismic", None), "phi_eq", 0.80) or 0.80), 3),
            "drift_nu": round(float(getattr(getattr(info, "seismic", None), "drift_nu", 0.50) or 0.50), 3),
            "drift_limit_ratio": round(float(getattr(getattr(info, "seismic", None), "drift_limit_ratio", 0.005) or 0.005), 5),
        },
        "special_loads": [
            (
                getattr(sp, "load_id", ""),
                getattr(sp, "name", ""),
                getattr(sp, "story_index", 0),
                getattr(sp, "bay_key", ""),
                float(getattr(sp, "gk_kN", 0.0) or 0.0),
                float(getattr(sp, "qk_kN", 0.0) or 0.0),
                float(getattr(sp, "gamma_f_g", 1.1) or 1.1),
                float(getattr(sp, "gamma_f_q", 1.3) or 1.3),
            )
            for sp in (getattr(info, "special_loads", None) or [])
        ],
        "stories_loads": [
            {
                "name": s.name,
                "usage": s.usage,
                "height_m": float(s.height_m),
                "bay_loads": {
                    k: (
                        v.finishing_preset,
                        v.usage_code,
                        float(v.qk_override_kN_m2),
                        float(v.extra_dead_kN_m2),
                        float(v.partition_equiv_kN_m2),
                    )
                    for k, v in sorted((s.bay_loads or {}).items())
                },
                "walls": [
                    (
                        w.segment_id,
                        int(w.thickness_mm),
                        round(float(w.opening_ratio), 4),
                        str(w.brick_type),
                        round(float(w.custom_height_m), 3),
                    )
                    for w in (s.walls or [])
                ],
                "slab_partition_walls": [
                    (
                        pw.wall_id,
                        pw.bay_key,
                        float(pw.length_m),
                        float(pw.height_m),
                        int(pw.thickness_mm),
                        round(float(pw.opening_ratio), 4),
                        str(pw.brick_type),
                    )
                    for pw in (s.slab_partition_walls or [])
                ],
            }
            for s in info.stories
        ],
        "ground_floor_slab": {
            "system": gcfg.get("system"),
            "transfer_to_foundation": bool(gcfg.get("transfer_to_foundation", True)),
            "bay_modes": gcfg.get("bay_modes") or {},
            "bay_thickness_mm": gcfg.get("bay_thickness_mm") or {},
            "bay_loads": gcfg.get("bay_loads") or {},
        },
        "ground_walls": gwalls,
        "substructure_summary": resolved.boq_summary(),
        "basement": {
            "enabled": bool(getattr(getattr(info, "basement", None), "enabled", False)),
            "mode": str(getattr(getattr(info, "basement", None), "mode", "ban_ham") or "ban_ham"),
            "clear_height_m": round(float(getattr(getattr(info, "basement", None), "clear_height_m", 2.4) or 2.4), 3),
            "buried_depth_m": round(float(getattr(getattr(info, "basement", None), "buried_depth_m", 1.6) or 1.6), 3),
            "wall_thick_mm": int(getattr(getattr(info, "basement", None), "wall_thick_mm", 250) or 250),
            "bottom_slab_mm": int(getattr(getattr(info, "basement", None), "bottom_slab_mm", 300) or 300),
            "anti_uplift_method": str(getattr(getattr(info, "basement", None), "anti_uplift_method", "tu_trong_ket_cau") or "tu_trong_ket_cau"),
            "surcharge_q_kPa": round(float(getattr(getattr(info, "basement", None), "surcharge_q_kPa", 10.0) or 0.0), 3),
            "soil_phi_deg": round(float(getattr(getattr(info, "basement", None), "soil_phi_deg", 24.0) or 24.0), 3),
            "water_table_depth_m": round(float(getattr(getattr(info, "basement", None), "water_table_depth_m", -1.0)), 3),
            "soil_groundwater_depth_m": round(float(getattr(getattr(info, "soil", None), "groundwater_depth_m", 3.0) or 3.0), 3),
            "anchor_pile_count": int(getattr(getattr(info, "basement", None), "anchor_pile_count", 0) or 0),
            "anchor_pile_tension_kN": round(float(getattr(getattr(info, "basement", None), "anchor_pile_tension_kN", 120.0) or 120.0), 2),
        },
        "stairwell": {
            "enabled": bool(info.stairwell.enabled),
            "type": str(getattr(info.stairwell, "stair_type_code", "")),
            "dir": str(info.stairwell.span_direction),
            "bay": (int(info.stairwell.bay_ix), int(info.stairwell.bay_iy)),
            "waist_mm": int(info.stairwell.waist_mm),
        },
    }
