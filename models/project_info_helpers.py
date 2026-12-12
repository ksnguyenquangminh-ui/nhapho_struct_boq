"""Các hàm xử lý hình học chuyên sâu, đồng bộ mặt bằng tầng và giải mã JSON cho ProjectInfo."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from models.steel_townhouse_model import SteelTownhouseConfig
from models.steel_zamil_model import SteelZamilConfig
from datetime import datetime
from typing import Any, Dict, List, Tuple

from models.project_submodels import (
    BAY_MODES,
    BEAM_TYPES,
    WALL_BRICK_TYPES,
    STAIR_ANCHORS,
    make_story_tag,
    make_column_axis_id,
    make_column_full_id,
    make_beam_full_id,
    make_slab_panel_id,
    make_foundation_id,
    get_wall_height_on_story_beam_m,
    MaterialSelection,
    GridSystem,
    WallSegment,
    SlabLoadConfig,
    SlabPartitionWall,
    StairwellConfig,
    ElevatorConfig,
    BasementConfig,
    PlantedColumnConfig,
    SpecialLoadItem,
    StoryBeam,
    PreliminarySizingConfig,
    StoryConfig,
    SoilConfig,
    generate_default_bay_modes,
    generate_default_story_beams,
    generate_default_walls,
    SeismicConfig,
)
from models.project_standards_meta import (
    BUILDING_GRADE_ORDER,
    BUILDING_GRADE_OPTIONS,
    classify_building_grade_tt34,
    resolve_effective_building_grade,
    make_default_story_name,
    get_story_slab_level_name,
    get_story_scope_note,
    WIND_SIDE_EXPOSURE_OPTIONS,
    get_effective_tie_beam_dims,
    TIE_BEAM_DIRECTION_OPTIONS,
    TIE_BEAM_PLACEMENT_OPTIONS,
    get_tie_beam_role_meta,
)

def _pi_get_planted_column_geometry(self, pc: PlantedColumnConfig) -> Dict[str, Any] | None:
    """Giải mã hình học & dầm chuyển đỡ 1 cột cấy theo hệ lưới và danh sách tầng hiện hành."""
    if not bool(getattr(pc, "enabled", True)) or len(self.stories) < 2:
        return None
    n_st = len(self.stories)
    t_idx = max(0, min(int(pc.transfer_story_index), n_st - 2))
    s_start = t_idx + 1
    s_end = max(s_start, min(int(pc.end_story_index), n_st - 1))

    dir_u = str(pc.beam_direction or "X").upper()
    if dir_u not in ("X", "Y"):
        dir_u = "X"
    x_spans = self.grid.x_spans_m
    y_spans = self.grid.y_spans_m
    x_labels = self.grid.x_labels
    y_labels = self.grid.y_labels
    x_coords = self.grid.x_coords_m
    y_coords = self.grid.y_coords_m

    if dir_u == "X":
        ax_lbl = pc.axis_label if pc.axis_label in y_labels else y_labels[0]
        iy = y_labels.index(ax_lbl)
        sp_idx = max(0, min(int(pc.span_index), len(x_spans) - 1))
        span_m = float(x_spans[sp_idx])
        r_pos = max(0.15, min(0.85, float(pc.pos_ratio or 0.50)))
        a_m = round(r_pos * span_m, 3)
        x_m = round(x_coords[sp_idx] + a_m, 3)
        y_m = round(y_coords[iy], 3)
        grid_eid = f"BX-{ax_lbl}-{sp_idx}"
        node_i = make_column_axis_id(x_labels[sp_idx], ax_lbl)
        node_j = make_column_axis_id(x_labels[sp_idx + 1], ax_lbl)
        def_b_lbl = f"DC-{ax_lbl}({x_labels[sp_idx]}-{x_labels[sp_idx + 1]})"
        def_b, def_h = int(self.preliminary.main_beam_b_mm), int(self.preliminary.main_beam_h_mm)
    else:
        ax_lbl = pc.axis_label if pc.axis_label in x_labels else x_labels[0]
        ix = x_labels.index(ax_lbl)
        sp_idx = max(0, min(int(pc.span_index), len(y_spans) - 1))
        span_m = float(y_spans[sp_idx])
        r_pos = max(0.15, min(0.85, float(pc.pos_ratio or 0.50)))
        a_m = round(r_pos * span_m, 3)
        x_m = round(x_coords[ix], 3)
        y_m = round(y_coords[sp_idx] + a_m, 3)
        grid_eid = f"BY-{ax_lbl}-{sp_idx}"
        node_i = make_column_axis_id(ax_lbl, y_labels[sp_idx])
        node_j = make_column_axis_id(ax_lbl, y_labels[sp_idx + 1])
        def_b_lbl = f"DD-{ax_lbl}({y_labels[sp_idx]}-{y_labels[sp_idx + 1]})"
        def_b, def_h = int(self.preliminary.sec_beam_b_mm), int(self.preliminary.sec_beam_h_mm)

    t_story = self.stories[t_idx]
    bm_obj = self.find_grid_beam(t_story, dir_u, ax_lbl, sp_idx)
    bm_b = int(bm_obj.b_mm) if bm_obj is not None else def_b
    bm_h = int(bm_obj.h_mm) if bm_obj is not None else def_h
    bm_lbl = (bm_obj.label if bm_obj is not None and bm_obj.label else def_b_lbl)
    t_beam_full_id = make_beam_full_id(bm_lbl, t_idx)

    range_lbl = (
        self.stories[s_start].name
        if s_start == s_end
        else f"{self.stories[s_start].name} → {self.stories[s_end].name}"
    )
    return {
        "grid_beam_id": grid_eid,
        "transfer_beam_id": t_beam_full_id,
        "transfer_beam_label": bm_lbl,
        "transfer_s_idx": t_idx,
        "transfer_story_name": get_story_slab_level_name(self.stories, t_idx),
        "start_s_idx": s_start,
        "end_s_idx": s_end,
        "story_range_label": range_lbl,
        "beam_direction": dir_u,
        "axis_label": ax_lbl,
        "span_index": sp_idx,
        "span_m": span_m,
        "pos_ratio": r_pos,
        "a_m": a_m,
        "pos_m": a_m,
        "x_m": x_m,
        "y_m": y_m,
        "node_i": node_i,
        "node_j": node_j,
        "beam_b_mm": bm_b,
        "beam_h_mm": bm_h,
        "col_b_mm": max(180, int(pc.b_mm or 200)),
        "col_h_mm": max(200, int(pc.h_mm or 300)),
    }


def _pi_calc_planted_column_base_loads(self, pc: PlantedColumnConfig) -> Dict[str, float]:
    """Tính thống nhất tải tập trung chân cột cấy (chưa nhân γ_n) dùng chung cho Tab 2, FEM Tab 3 & Bước 4."""
    geom = self.get_planted_column_geometry(pc)
    if geom is None:
        return {
            "g_std_kN": 0.0, "g_des_kN": 0.0, "q_std_kN": 0.0, "q_des_kN": 0.0,
            "total_std_kN": 0.0, "total_des_kN": 0.0, "n_stories_above": 0, "total_height_m": 0.0,
        }
    s_start = int(geom["start_s_idx"])
    s_end = int(geom["end_s_idx"])
    cb_m = float(geom["col_b_mm"]) / 1000.0
    ch_m = float(geom["col_h_mm"]) / 1000.0
    trib_a = max(0.0, float(pc.trib_area_m2 or 0.0))
    h_s_m = max(0.10, float(self.preliminary.slab_h_mm or 120) / 1000.0)

    g_std = 0.0
    g_des = 0.0
    q_std = 0.0
    q_des = 0.0
    tot_h = 0.0

    for si in range(s_start, s_end + 1):
        st = self.stories[si]
        h_m = max(2.2, float(st.height_m or 3.4))
        tot_h += h_m
        # Tự trọng đoạn cột cấy
        g_col_k = cb_m * ch_m * h_m * 25.0
        g_std += g_col_k
        g_des += 1.10 * g_col_k
        # Tải sàn + hoàn thiện + tường quy đổi trên diện tích truyền tải cột cấy
        if trib_a > 1e-6:
            g_flr_k = (h_s_m * 25.0 + 1.50 + (0.50 if st.is_roof else 2.20)) * trib_a
            q_flr_k = (0.75 if st.is_roof else 1.50) * trib_a
            g_std += g_flr_k
            g_des += 1.15 * g_flr_k
            q_std += q_flr_k
            q_des += 1.30 * q_flr_k

    ex_g = max(0.0, float(pc.extra_gk_kN or 0.0))
    ex_q = max(0.0, float(pc.extra_qk_kN or 0.0))
    g_std += ex_g
    g_des += 1.15 * ex_g
    q_std += ex_q
    q_des += 1.30 * ex_q

    return {
        "g_std_kN": round(g_std, 2),
        "g_des_kN": round(g_des, 2),
        "q_std_kN": round(q_std, 2),
        "q_des_kN": round(q_des, 2),
        "total_std_kN": round(g_std + q_std, 2),
        "total_des_kN": round(g_des + q_des, 2),
        "n_stories_above": int(s_end - s_start + 1),
        "total_height_m": round(tot_h, 2),
    }


def _pi_get_effective_special_loads(self) -> List[SpecialLoadItem]:
    """Trả về danh sách tải trọng đặc biệt người dùng khai báo + tải tự sinh từ Thang máy gia đình (nếu bật)."""
    out = list(self.special_loads or [])
    ev = self.elevator
    if not ev.enabled or not self.stories:
        return out
    ix, iy = self.get_elevator_bay()
    bay_key = f"{ix}-{iy}"
    s0 = max(0, min(int(ev.start_story_index), len(self.stories) - 1))
    s1 = max(s0, min(int(ev.end_story_index), len(self.stories) - 1))
    w = max(1.0, float(ev.shaft_w_m or 1.6))
    l = max(1.0, float(ev.shaft_l_m or 1.6))
    perim = 2.0 * (w + l)
    cap_kN = max(2.5, float(ev.capacity_kg or 450) * 0.01)
    cabin_dead_kN = 5.5 + 0.85 * cap_kN
    counterweight_kN = cabin_dead_kN + 0.45 * cap_kN
    machine_dead_kN = (6.5 if ev.machine_roomless else 10.5) + 0.35 * cap_kN
    for s_idx in range(s0, s1 + 1):
        h_st = max(2.2, float(self.stories[s_idx].height_m))
        if ev.shaft_type == "vach_btct":
            tw = max(0.14, float(ev.wall_thick_mm or 180) / 1000.0)
            # Trừ ~20% diện tích cửa tầng thang máy
            g_shaft = (perim * h_st * tw * 0.80) * 25.0
        else:
            bc = max(0.18, float(ev.col_size_mm or 200) / 1000.0)
            v_cols = 4.0 * (bc ** 2) * h_st
            v_ties = 2.0 * perim * (bc * 0.20)
            g_brick = max(0.0, (perim * h_st * 0.72) * 0.11 * 18.0)
            g_shaft = (v_cols + v_ties) * 25.0 + g_brick
        g_story = round(g_shaft + 1.5, 2)
        q_story = 0.0
        if s_idx == s1:
            # Tầng đỉnh giếng chịu thêm dầm đỉnh + máy kéo + tải treo cabin & đối trọng
            g_top = machine_dead_kN + cabin_dead_kN + counterweight_kN
            g_story = round(g_story + g_top, 2)
            q_story = round(cap_kN * 1.5, 2)
        out.append(
            SpecialLoadItem(
                load_id=f"EV-S{s_idx + 1}",
                name=f"Thang máy {ev.capacity_kg}kg ({self.stories[s_idx].name})",
                story_index=s_idx,
                bay_key=bay_key,
                gk_kN=g_story,
                qk_kN=q_story,
                gamma_f_g=1.1,
                gamma_f_q=1.3,
            )
        )
    return out


def _resolve_stairwell_global_rect_from_dt(
    info: Any, story_index: int
) -> Tuple[float, float, float, float] | None:
    """Tính tọa độ (x0, y0, x1, y1) toàn mặt bằng của cầu thang khi neo trực tiếp vào Dầm chiếu tới (DT)."""
    sw = getattr(info, "stairwell", None)
    if sw is None or not getattr(sw, "enabled", False):
        return None
    dt_id = str(getattr(sw, "landing_dt_beam_id", "") or "").strip()
    if not dt_id:
        return None
    stories = getattr(info, "stories", None) or []
    target_bm = None
    if 0 <= int(story_index) < len(stories):
        for bm in getattr(stories[int(story_index)], "beams", None) or []:
            if getattr(bm, "active", True) and str(bm.beam_id) == dt_id:
                target_bm = bm
                break
    if target_bm is None:
        for st in stories:
            for bm in getattr(st, "beams", None) or []:
                if getattr(bm, "active", True) and str(bm.beam_id) == dt_id:
                    target_bm = bm
                    break
            if target_bm is not None:
                break
    if target_bm is None:
        return None
    tot_w = max(1.0, float(getattr(info.grid, "total_width_m", 4.5) or 4.5))
    tot_l = max(1.0, float(getattr(info.grid, "total_length_m", 16.5) or 16.5))
    w_st = min(max(0.8, float(getattr(sw, "width_m", 2.4) or 2.4)), tot_w)
    l_st = min(max(0.8, float(getattr(sw, "length_m", 4.0) or 4.0)), tot_l)
    dt_anc = str(getattr(sw, "dt_anchor", "Giữa") or "Giữa")
    ext_side = -1 if int(getattr(sw, "dt_extend_side", 1) or 1) < 0 else 1
    x1, y1 = float(target_bm.x1_m), float(target_bm.y1_m)
    x2, y2 = float(target_bm.x2_m), float(target_bm.y2_m)
    is_horiz = abs(y2 - y1) <= abs(x2 - x1)
    if is_horiz:
        bx_min, bx_max = min(x1, x2), max(x1, x2)
        by = 0.5 * (y1 + y2)
        if dt_anc == "Trái":
            sx0, sx1 = bx_min, bx_min + w_st
        elif dt_anc == "Phải":
            sx0, sx1 = bx_max - w_st, bx_max
        else:
            mid_x = 0.5 * (bx_min + bx_max)
            sx0, sx1 = mid_x - 0.5 * w_st, mid_x + 0.5 * w_st
        if sx0 < 0.0:
            sx0, sx1 = 0.0, min(tot_w, w_st)
        if sx1 > tot_w:
            sx0, sx1 = max(0.0, tot_w - w_st), tot_w
        if ext_side >= 0:
            sy0, sy1 = by, by + l_st
            if sy1 > tot_l + 1e-3 and by - l_st >= -1e-3:
                sy0, sy1 = by - l_st, by
        else:
            sy0, sy1 = by - l_st, by
            if sy0 < -1e-3 and by + l_st <= tot_l + 1e-3:
                sy0, sy1 = by, by + l_st
        sy0 = max(0.0, min(tot_l - 0.4, sy0))
        sy1 = max(sy0 + 0.4, min(tot_l, sy1))
        return (round(sx0, 3), round(sy0, 3), round(sx1, 3), round(sy1, 3))
    by_min, by_max = min(y1, y2), max(y1, y2)
    bx = 0.5 * (x1 + x2)
    if dt_anc == "Trái":
        sy0, sy1 = by_min, by_min + l_st
    elif dt_anc == "Phải":
        sy0, sy1 = by_max - l_st, by_max
    else:
        mid_y = 0.5 * (by_min + by_max)
        sy0, sy1 = mid_y - 0.5 * l_st, mid_y + 0.5 * l_st
    if sy0 < 0.0:
        sy0, sy1 = 0.0, min(tot_l, l_st)
    if sy1 > tot_l:
        sy0, sy1 = max(0.0, tot_l - l_st), tot_l
    if ext_side >= 0:
        sx0, sx1 = bx, bx + w_st
        if sx1 > tot_w + 1e-3 and bx - w_st >= -1e-3:
            sx0, sx1 = bx - w_st, bx
    else:
        sx0, sx1 = bx - w_st, bx
        if sx0 < -1e-3 and bx + w_st <= tot_w + 1e-3:
            sx0, sx1 = bx, bx + w_st
    sx0 = max(0.0, min(tot_w - 0.4, sx0))
    sx1 = max(sx0 + 0.4, min(tot_w, sx1))
    return (round(sx0, 3), round(sy0, 3), round(sx1, 3), round(sy1, 3))


def _pi_get_stairwell_rect_in_bay(
    self, story_index: int, ix: int, iy: int
) -> Tuple[float, float, float, float] | None:
    """
    Trả về tọa độ hình chữ nhật (x0, y0, x1, y1) của ô cầu thang nếu nằm trong ô lưới (ix, iy)
    tại tầng story_index; trả về None nếu ô không có cầu thang.
    """
    if story_index < 0 or story_index >= len(self.stories):
        return None
    xs = self.grid.x_coords_m
    ys = self.grid.y_coords_m
    if ix < 0 or ix >= len(self.grid.x_spans_m) or iy < 0 or iy >= len(self.grid.y_spans_m):
        return None

    bx0, bx1 = xs[ix], xs[ix + 1]
    by0, by1 = ys[iy], ys[iy + 1]
    story = self.stories[story_index]
    mode = self.get_bay_mode(story, ix, iy)

    sw = self.stairwell
    if self.is_stairwell_on_story(story_index):
        dt_rect = _resolve_stairwell_global_rect_from_dt(self, story_index)
        if dt_rect is not None:
            rx0, ry0, rx1, ry1 = dt_rect
            cx0, cy0 = max(bx0, rx0), max(by0, ry0)
            cx1, cy1 = min(bx1, rx1), min(by1, ry1)
            if (cx1 - cx0) > 0.15 and (cy1 - cy0) > 0.15:
                return (round(cx0, 3), round(cy0, 3), round(cx1, 3), round(cy1, 3))
        elif sw.bay_ix == ix and sw.bay_iy == iy:
            if sw.full_bay:
                return (bx0, by0, bx1, by1)
            w_st = min(max(0.8, float(sw.width_m)), bx1 - bx0)
            l_st = min(max(0.8, float(sw.length_m)), by1 - by0)
            if sw.anchor == "Phải":
                return (round(bx1 - w_st, 3), by0, bx1, round(by0 + l_st, 3))
            if sw.anchor == "Giữa":
                mx_b = 0.5 * (bx0 + bx1)
                return (round(mx_b - 0.5 * w_st, 3), by0, round(mx_b + 0.5 * w_st, 3), round(by0 + l_st, 3))
            if sw.anchor == "Trên":
                return (bx0, round(by1 - l_st, 3), round(bx0 + w_st, 3), by1)
            if sw.anchor == "Dưới":
                return (bx0, by0, round(bx0 + w_st, 3), round(by0 + l_st, 3))
            # Mặc định: "Trái"
            return (bx0, by0, round(bx0 + w_st, 3), round(by0 + l_st, 3))

    if mode == "Cầu thang":
        return (bx0, by0, bx1, by1)
    return None


def _pi_analyze_bay_stairwell_geometry(
    self, story_index: int, ix: int, iy: int
) -> Dict[str, Any]:
    """
    Phân tích đồng bộ hình học lỗ mở cầu thang trong ô lưới (ix, iy) tại tầng story_index
    cho toàn bộ Bước 4 (Thiết kế sàn), Bước 5 (BOQ & BBS) và Bản vẽ 2D/DXF.
    - Trả về kích thước thiết kế thực tế của phần bản sàn còn lại (nếu lỗ cắt suốt 1 chiều ô),
      cờ chống trừ kép BOQ (`opening_deducted_in_dims`, `unsubtracted_void_m2`),
      hình chữ nhật sàn còn lại lớn nhất (`rem_rect`) và danh sách mép tự do cắt sàn (`free_edges`).
    """
    xs = self.grid.x_coords_m
    ys = self.grid.y_coords_m
    bx0, bx1 = float(xs[ix]), float(xs[ix + 1])
    by0, by1 = float(ys[iy]), float(ys[iy + 1])
    lx = max(0.0, bx1 - bx0)
    ly = max(0.0, by1 - by0)
    bay_area = lx * ly
    story = self.stories[story_index] if 0 <= story_index < len(self.stories) else None
    mode = self.get_bay_mode(story, ix, iy) if story is not None else "Sàn chính"
    sw_rect = self.get_stairwell_rect_in_bay(story_index, ix, iy)

    if mode in ("Trống", "Cầu thang"):
        return {
            "bay_rect": (bx0, by0, bx1, by1),
            "sw_rect": sw_rect if mode == "Cầu thang" else None,
            "bay_area_m2": round(bay_area, 4),
            "sw_area_m2": round(bay_area if mode == "Cầu thang" else 0.0, 4),
            "net_area_m2": 0.0,
            "is_full_opening": True,
            "is_strip_cut": False,
            "rem_rect": None,
            "design_lx_m": 0.0,
            "design_ly_m": 0.0,
            "opening_deducted_in_dims": False,
            "unsubtracted_void_m2": 0.0,
            "free_edges": [],
        }

    ev_void = self.get_elevator_void_rect_in_bay(story_index, ix, iy)
    ev_void_area = 0.0
    if ev_void is not None:
        ex0_v = max(bx0, min(bx1, float(ev_void[0])))
        ey0_v = max(by0, min(by1, float(ev_void[1])))
        ex1_v = max(ex0_v, min(bx1, float(ev_void[2])))
        ey1_v = max(ey0_v, min(by1, float(ev_void[3])))
        ev_void_area = max(0.0, (ex1_v - ex0_v) * (ey1_v - ey0_v))

    if sw_rect is None:
        net_ev = max(0.0, bay_area - ev_void_area)
        return {
            "bay_rect": (bx0, by0, bx1, by1),
            "sw_rect": None,
            "ev_void_rect": ev_void,
            "bay_area_m2": round(bay_area, 4),
            "sw_area_m2": 0.0,
            "elevator_opening_area_m2": round(ev_void_area, 4),
            "net_area_m2": round(net_ev, 4),
            "is_full_opening": (net_ev <= 1e-4),
            "is_strip_cut": False,
            "rem_rect": (bx0, by0, bx1, by1) if net_ev > 1e-4 else None,
            "design_lx_m": round(lx, 3) if net_ev > 1e-4 else 0.0,
            "design_ly_m": round(ly, 3) if net_ev > 1e-4 else 0.0,
            "opening_deducted_in_dims": False,
            "unsubtracted_void_m2": round(ev_void_area, 4),
            "free_edges": [],
        }

    rx0 = max(bx0, min(bx1, float(sw_rect[0])))
    ry0 = max(by0, min(by1, float(sw_rect[1])))
    rx1 = max(rx0, min(bx1, float(sw_rect[2])))
    ry1 = max(ry0, min(by1, float(sw_rect[3])))
    sw_area = max(0.0, (rx1 - rx0) * (ry1 - ry0))
    net_area = max(0.0, bay_area - sw_area)

    if net_area <= 1e-4:
        return {
            "bay_rect": (bx0, by0, bx1, by1),
            "sw_rect": (rx0, ry0, rx1, ry1),
            "bay_area_m2": round(bay_area, 4),
            "sw_area_m2": round(bay_area, 4),
            "net_area_m2": 0.0,
            "is_full_opening": True,
            "is_strip_cut": False,
            "rem_rect": None,
            "design_lx_m": 0.0,
            "design_ly_m": 0.0,
            "opening_deducted_in_dims": False,
            "unsubtracted_void_m2": 0.0,
            "free_edges": [],
        }

    tol = 0.06
    free_edges: List[Dict[str, Any]] = []
    if rx0 - bx0 > tol and (ry1 - ry0) > 0.10:
        free_edges.append({
            "side": "trái",
            "orientation": "Y",
            "x0": rx0, "y0": ry0, "x1": rx0, "y1": ry1,
            "length_m": round(ry1 - ry0, 3),
            "outward_dir": -1,
        })
    if bx1 - rx1 > tol and (ry1 - ry0) > 0.10:
        free_edges.append({
            "side": "phải",
            "orientation": "Y",
            "x0": rx1, "y0": ry0, "x1": rx1, "y1": ry1,
            "length_m": round(ry1 - ry0, 3),
            "outward_dir": 1,
        })
    if ry0 - by0 > tol and (rx1 - rx0) > 0.10:
        free_edges.append({
            "side": "dưới",
            "orientation": "X",
            "x0": rx0, "y0": ry0, "x1": rx1, "y1": ry0,
            "length_m": round(rx1 - rx0, 3),
            "outward_dir": -1,
        })
    if by1 - ry1 > tol and (rx1 - rx0) > 0.10:
        free_edges.append({
            "side": "trên",
            "orientation": "X",
            "x0": rx0, "y0": ry1, "x1": rx1, "y1": ry1,
            "length_m": round(rx1 - rx0, 3),
            "outward_dir": 1,
        })

    # Kiểm tra lỗ mở chạy suốt 1 chiều (chừa đúng 1 dải bản sàn chữ nhật còn lại)
    spans_full_y = (ry0 - by0 <= tol) and (by1 - ry1 <= tol)
    spans_full_x = (rx0 - bx0 <= tol) and (bx1 - rx1 <= tol)
    rem_candidates: List[Tuple[float, Tuple[float, float, float, float]]] = []
    if rx0 - bx0 > tol:
        r = (bx0, by0, rx0, by1)
        rem_candidates.append(((r[2] - r[0]) * (r[3] - r[1]), r))
    if bx1 - rx1 > tol:
        r = (rx1, by0, bx1, by1)
        rem_candidates.append(((r[2] - r[0]) * (r[3] - r[1]), r))
    if ry0 - by0 > tol:
        r = (bx0, by0, bx1, ry0)
        rem_candidates.append(((r[2] - r[0]) * (r[3] - r[1]), r))
    if by1 - ry1 > tol:
        r = (bx0, ry1, bx1, by1)
        rem_candidates.append(((r[2] - r[0]) * (r[3] - r[1]), r))

    rem_rect = max(rem_candidates, key=lambda it: it[0])[1] if rem_candidates else (bx0, by0, bx1, by1)
    is_strip_cut = False
    if spans_full_y and ((rx0 - bx0 <= tol) ^ (bx1 - rx1 <= tol)):
        is_strip_cut = True
        rem_rect = (rx1, by0, bx1, by1) if (rx0 - bx0 <= tol) else (bx0, by0, rx0, by1)
    elif spans_full_x and ((ry0 - by0 <= tol) ^ (by1 - ry1 <= tol)):
        is_strip_cut = True
        rem_rect = (bx0, ry1, bx1, by1) if (ry0 - by0 <= tol) else (bx0, by0, bx1, ry0)

    if is_strip_cut:
        des_lx = max(0.30, round(rem_rect[2] - rem_rect[0], 3))
        des_ly = max(0.30, round(rem_rect[3] - rem_rect[1], 3))
        opening_deducted = True
        unsub_void = 0.0
    else:
        des_lx = round(lx, 3)
        des_ly = round(ly, 3)
        opening_deducted = False
        unsub_void = round(sw_area, 4)

    return {
        "bay_rect": (bx0, by0, bx1, by1),
        "sw_rect": (rx0, ry0, rx1, ry1),
        "bay_area_m2": round(bay_area, 4),
        "sw_area_m2": round(sw_area, 4),
        "net_area_m2": round(net_area, 4),
        "is_full_opening": False,
        "is_strip_cut": is_strip_cut,
        "rem_rect": rem_rect,
        "design_lx_m": des_lx,
        "design_ly_m": des_ly,
        "opening_deducted_in_dims": opening_deducted,
        "unsubtracted_void_m2": unsub_void,
        "free_edges": free_edges,
    }


def _pi_ensure_story_layouts(self, force_reset: bool = False) -> None:
    """Đồng bộ ô sàn, chiều dày sàn, cột theo nút trục, tọa độ dầm lưới, cầu thang & tường theo lưới trục hiện tại."""
    valid_bay_keys = {
        f"{ix}-{iy}"
        for ix in range(len(self.grid.x_spans_m))
        for iy in range(len(self.grid.y_spans_m))
    }
    valid_load_keys = valid_bay_keys | {"BC-FRONT", "BC-REAR", "BC-LEFT", "BC-RIGHT"}
    from core.geometry.layout_resolver import sync_column_layout_with_grid

    sync_column_layout_with_grid(self)
    valid_col_axes = {
        make_column_axis_id(x_lbl, y_lbl)
        for x_lbl in self.grid.x_labels
        for y_lbl in self.grid.y_labels
    }
    max_x = self.grid.total_width_m
    max_y = self.grid.total_length_m

    # Giới hạn chỉ số ô cầu thang & tầng áp dụng nằm gọn trong lưới trục hiện hành
    nx_bays = max(1, len(self.grid.x_spans_m))
    ny_bays = max(1, len(self.grid.y_spans_m))
    n_st = max(1, len(self.stories))
    self.stairwell.bay_ix = max(0, min(int(self.stairwell.bay_ix), nx_bays - 1))
    self.stairwell.bay_iy = max(0, min(int(self.stairwell.bay_iy), ny_bays - 1))
    self.stairwell.start_story_index = max(0, min(int(self.stairwell.start_story_index), n_st - 1))
    self.stairwell.end_story_index = max(
        self.stairwell.start_story_index,
        min(int(self.stairwell.end_story_index), n_st - 1),
    )

    # Đồng bộ danh sách tường chung (nếu dự án dùng self.walls)
    if self.walls:
        fresh_global_walls = generate_default_walls(self.grid, preset="typical")
        old_gw = {w.segment_id: w for w in self.walls}
        for nw in fresh_global_walls:
            if nw.segment_id in old_gw:
                nw.thickness_mm = old_gw[nw.segment_id].thickness_mm
                nw.opening_ratio = old_gw[nw.segment_id].opening_ratio
                nw.brick_type = old_gw[nw.segment_id].brick_type
                nw.custom_height_m = old_gw[nw.segment_id].custom_height_m
        self.walls = fresh_global_walls

    # Lọc tải đặc biệt nếu tầng/ô không còn hợp lệ
    if self.special_loads:
        self.special_loads = [
            sp
            for sp in self.special_loads
            if 0 <= sp.story_index < len(self.stories) and sp.bay_key in valid_load_keys
        ]

    for idx, story in enumerate(self.stories):
        # 1. Ô sàn & chiều dày riêng từng ô
        if force_reset or set(story.bay_modes.keys()) != valid_bay_keys:
            old_modes = dict(story.bay_modes)
            fresh = generate_default_bay_modes(self.grid, is_roof=story.is_roof)
            if not force_reset:
                for k in valid_bay_keys:
                    if k in old_modes:
                        fresh[k] = old_modes[k]
            story.bay_modes = fresh

        if force_reset or set(story.bay_thickness_mm.keys()) != valid_bay_keys:
            old_th = dict(story.bay_thickness_mm)
            story.bay_thickness_mm = {
                k: (int(old_th[k]) if (not force_reset and k in old_th) else int(self.preliminary.slab_h_mm))
                for k in valid_bay_keys
            }

        if force_reset:
            story.front_cantilever_h_mm = int(self.preliminary.slab_h_mm)
            story.rear_cantilever_h_mm = int(self.preliminary.slab_h_mm)
            story.left_cantilever_h_mm = int(self.preliminary.slab_h_mm)
            story.right_cantilever_h_mm = int(self.preliminary.slab_h_mm)
            story.bay_loads = {}
            story.slab_partition_walls = []
        else:
            story.bay_loads = {k: v for k, v in story.bay_loads.items() if k in valid_load_keys}
            story.slab_partition_walls = [
                pw for pw in story.slab_partition_walls if pw.bay_key in valid_bay_keys
            ]

        # 2. Tiết diện cột riêng từng nút trục trong tầng
        if isinstance(getattr(self, "column_layout", None), dict) and self.column_layout and idx == 0:
            from core.geometry.layout_resolver import sync_column_layout_with_grid
            sync_column_layout_with_grid(self, mutate=True)
        if isinstance(getattr(story, 'column_layout', None), dict) and story.column_layout:
            from core.geometry.layout_resolver import sync_story_column_layout
            sync_story_column_layout(self, idx)
        if force_reset or set(story.column_sections.keys()) != valid_col_axes:
            old_cols = dict(story.column_sections)
            story.column_sections = {
                ax: (
                    [int(old_cols[ax][0]), int(old_cols[ax][1])]
                    if (not force_reset and ax in old_cols and len(old_cols[ax]) >= 2)
                    else [int(self.preliminary.col_b_mm), int(self.preliminary.col_h_mm)]
                )
                for ax in sorted(valid_col_axes)
            }

        # 3. Hệ dầm tầng: LUÔN đồng bộ tọa độ bám khít lưới trục mới, bảo toàn b/h/active & dầm phụ DP
        cur_grid_beams = [b for b in story.beams if not b.is_secondary]
        old_b_map = {b.beam_id: b for b in cur_grid_beams}
        old_max_x = max((max(float(b.x1_m), float(b.x2_m)) for b in cur_grid_beams), default=max_x)
        old_max_y = max((max(float(b.y1_m), float(b.y2_m)) for b in cur_grid_beams), default=max_y)
        fresh_beams = generate_default_story_beams(self.grid, self.preliminary)
        if not force_reset:
            for nb in fresh_beams:
                if nb.beam_id in old_b_map:
                    ob = old_b_map[nb.beam_id]
                    nb.b_mm = ob.b_mm
                    nb.h_mm = ob.h_mm
                    nb.active = ob.active
                    nb.beam_type = ob.beam_type
                    nb.label = ob.label
                    ob_role = str(getattr(ob, "position_role", "") or "")
                    if ob_role:
                        nb_is_edge = (str(nb.position_role) == "Dầm biên")
                        ob_is_horiz = abs(float(ob.y2_m) - float(ob.y1_m)) <= abs(float(ob.x2_m) - float(ob.x1_m))
                        if ob_is_horiz:
                            ym_o = 0.5 * (float(ob.y1_m) + float(ob.y2_m))
                            ob_was_edge = (abs(ym_o) <= 1e-3 or abs(ym_o - old_max_y) <= 1e-3)
                        else:
                            xm_o = 0.5 * (float(ob.x1_m) + float(ob.x2_m))
                            ob_was_edge = (abs(xm_o) <= 1e-3 or abs(xm_o - old_max_x) <= 1e-3)
                        # Chỉ bảo toàn lựa chọn Dầm biên/Dầm giữa khi dầm vẫn thuộc biên lưới như cũ;
                        # nếu đổi lưới khiến dầm chuyển từ biên <-> giữa thì bắt buộc nhận vai trò mới theo lưới
                        if nb_is_edge and ob_was_edge:
                            nb.position_role = ob_role
                    if getattr(ob, "end_release", ""):
                        nb.end_release = ob.end_release
                    if getattr(ob, "stair_beam_role", ""):
                        nb.stair_beam_role = ob.stair_beam_role

        cur_sec_beams: List[StoryBeam] = []
        if not force_reset:
            # Cho phép dầm vẽ thêm (Dầm console / Dầm môi) vươn tự do ngoài biên lưới tối đa 3.5m kể cả khi chưa bật ban công ở Tab Sàn
            min_bx = -round(max(3.5, float(getattr(story, "left_cantilever_m", 0.0) or 0.0)), 3)
            max_bx = round(max_x + max(3.5, float(getattr(story, "right_cantilever_m", 0.0) or 0.0)), 3)
            min_by = -round(max(3.5, float(getattr(story, "front_cantilever_m", 0.0) or 0.0)), 3)
            max_by = round(max_y + max(3.5, float(getattr(story, "rear_cantilever_m", 0.0) or 0.0)), 3)
            for sb in story.beams:
                if not sb.is_secondary:
                    continue
                sb.x1_m = round(min(max(min_bx, sb.x1_m), max_bx), 3)
                sb.x2_m = round(min(max(min_bx, sb.x2_m), max_bx), 3)
                sb.y1_m = round(min(max(min_by, sb.y1_m), max_by), 3)
                sb.y2_m = round(min(max(min_by, sb.y2_m), max_by), 3)
                if sb.length_m > 0.05:
                    cur_sec_beams.append(sb)
        story.beams = fresh_beams + cur_sec_beams

        # 4. Tường xây trên dầm: đồng bộ chiều dài cho cả dầm lưới & dầm phụ DP
        preset = "roof" if story.is_roof else "typical"
        old_by_id = {w.segment_id: w for w in story.walls}
        old_dp_by_bid = {
            (w.beam_id or w.segment_id): w
            for w in story.walls
            if w.direction == "DP" or (w.beam_id and not w.beam_id.startswith(("BX-", "BY-")))
        }
        new_walls = generate_default_walls(self.grid, preset=preset)
        if not force_reset and old_by_id:
            for nw in new_walls:
                if nw.segment_id in old_by_id:
                    ow = old_by_id[nw.segment_id]
                    nw.thickness_mm = ow.thickness_mm
                    nw.opening_ratio = ow.opening_ratio
                    nw.brick_type = ow.brick_type
                    nw.custom_height_m = ow.custom_height_m

        # Tự sinh / cập nhật dòng tường cho từng dầm phụ DP đang có (mặc định 0mm = chưa xây tường)
        if not force_reset:
            for dp_i, dp_bm in enumerate(cur_sec_beams):
                old_dp = old_dp_by_bid.get(dp_bm.beam_id)
                new_walls.append(
                    WallSegment(
                        segment_id=f"DPW-{dp_bm.beam_id}",
                        direction="DP",
                        axis_label=dp_bm.label,
                        span_index=dp_i,
                        span_name=f"Dầm phụ {dp_bm.label}",
                        length_m=dp_bm.length_m,
                        thickness_mm=old_dp.thickness_mm if old_dp else 0,
                        opening_ratio=old_dp.opening_ratio if old_dp else 0.0,
                        brick_type=old_dp.brick_type if old_dp else "tuong_gach_ong_xay_vua",
                        beam_id=dp_bm.beam_id,
                        custom_height_m=old_dp.custom_height_m if old_dp else 0.0,
                    )
                )
        story.walls = new_walls


def _pi_from_dict(cls, data: Dict[str, Any]) -> "ProjectInfo":
    if not isinstance(data, dict):
        data = {}
    materials = cls._safe_dc(MaterialSelection, data.get("materials", {}))
    grid = cls._safe_dc(GridSystem, data.get("grid", {}))
    soil = cls._safe_dc(SoilConfig, data.get("soil", {}))
    walls_raw = data.get("walls", [])
    walls = [cls._safe_dc(WallSegment, w) for w in walls_raw if isinstance(w, dict)] if isinstance(walls_raw, list) else []
    prelim_raw = data.get("preliminary", {})
    preliminary = cls._safe_dc(PreliminarySizingConfig, prelim_raw)
    fnd_prelim = {
        str(k): [int(v[0]), int(v[1])]
        for k, v in (data.get("foundation_prelim_dims") or {}).items()
        if isinstance(v, (list, tuple)) and len(v) >= 2
    }
    sw_raw = data.get("stairwell", {})
    stairwell = cls._safe_dc(StairwellConfig, sw_raw)
    ev_raw = data.get("elevator", {})
    elevator = cls._safe_dc(ElevatorConfig, ev_raw)
    bm_raw = data.get("basement", {})
    basement = cls._safe_dc(BasementConfig, bm_raw)
    planted_columns = [
        cls._safe_dc(PlantedColumnConfig, pc)
        for pc in (data.get("planted_columns") or [])
        if isinstance(pc, dict)
    ]
    fin_presets = data.get("finishing_presets", {})
    if not isinstance(fin_presets, dict):
        fin_presets = {}
    special_loads = [
        cls._safe_dc(SpecialLoadItem, sp)
        for sp in (data.get("special_loads") or [])
        if isinstance(sp, dict)
    ]

    stories: List[StoryConfig] = []
    for s in (data.get("stories") or []):
        if not isinstance(s, dict):
            continue
        s_walls = [cls._safe_dc(WallSegment, w) for w in (s.get("walls") or []) if isinstance(w, dict)]
        s_beams = [cls._safe_dc(StoryBeam, b) for b in (s.get("beams") or []) if isinstance(b, dict)]
        s_cols = {
            str(k): [int(v[0]), int(v[1])]
            for k, v in (s.get("column_sections") or {}).items()
            if isinstance(v, (list, tuple)) and len(v) >= 2
        }
        s_bay_loads = {
            str(k): cls._safe_dc(SlabLoadConfig, v)
            for k, v in (s.get("bay_loads") or {}).items()
            if isinstance(v, dict)
        }
        s_part_walls = [
            cls._safe_dc(SlabPartitionWall, pw)
            for pw in (s.get("slab_partition_walls") or [])
            if isinstance(pw, dict)
        ]
        stories.append(
            StoryConfig(
                name=s.get("name", "Tầng"),
                height_m=float(s.get("height_m", 3.4)),
                usage=s.get("usage", "A1_PHONG_O"),
                is_roof=bool(s.get("is_roof", False)),
                front_cantilever_m=float(s.get("front_cantilever_m", 0.0)),
                rear_cantilever_m=float(s.get("rear_cantilever_m", 0.0)),
                front_cantilever_h_mm=int(s.get("front_cantilever_h_mm", preliminary.slab_h_mm)),
                rear_cantilever_h_mm=int(s.get("rear_cantilever_h_mm", preliminary.slab_h_mm)),
                left_cantilever_m=float(s.get("left_cantilever_m", 0.0)),
                right_cantilever_m=float(s.get("right_cantilever_m", 0.0)),
                left_cantilever_h_mm=int(s.get("left_cantilever_h_mm", preliminary.slab_h_mm)),
                right_cantilever_h_mm=int(s.get("right_cantilever_h_mm", preliminary.slab_h_mm)),
                slab_openings=list(s.get("slab_openings") or []),
                slab_subpanel_overrides=dict(s.get("slab_subpanel_overrides") or {}),
                custom_slabs=[dict(cs) for cs in (s.get("custom_slabs") or []) if isinstance(cs, dict)],
                balcony_configs=dict(s.get("balcony_configs") or {}),
                bay_modes=dict(s.get("bay_modes", {})),
                bay_functions=dict(s.get("bay_functions") or {}),
                bay_thickness_mm={k: int(v) for k, v in s.get("bay_thickness_mm", {}).items()},
                column_sections=s_cols,
                column_layout=(dict(s.get("column_layout") or {}) if isinstance(s.get("column_layout"), dict) else {}),
                custom_columns=[dict(c) for c in (s.get("custom_columns") or []) if isinstance(c, dict)],
                beams=s_beams,
                walls=s_walls,
                bay_loads=s_bay_loads,
                slab_partition_walls=s_part_walls,
            )
        )

    return cls(
        project_name=data.get("project_name", "Dự án mới"),
        location=data.get("location", "TP. Hồ Chí Minh"),
        address=str(data.get("address", "") or ""),
        project_type=str(data.get("project_type", "Xây mới nhà phố") or "Xây mới nhà phố"),
        client_name=data.get("client_name", ""),
        client_phone=str(data.get("client_phone", "") or ""),
        design_unit=str(data.get("design_unit", "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA") or "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA"),
        engineer_name=data.get("engineer_name", ""),
        contractor_name=str(data.get("contractor_name", "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA") or "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA"),
        supervisor_name=str(data.get("supervisor_name", "") or ""),
        permit_number=str(data.get("permit_number", "") or ""),
        prelim_area_m2=max(0.0, float(data.get("prelim_area_m2", 0.0) or 0.0)),
        land_area_m2=round(float(data.get("land_area_m2", 0.0) or 0.0), 2),
        building_density_pct=round(float(data.get("building_density_pct", 100.0) or 100.0), 1),
        wind_zone=data.get("wind_zone", "II"),
        terrain_category=data.get("terrain_category", "C"),
        importance_class=data.get("importance_class", "C2 (Nhà ở dân dụng tiêu chuẩn < 7 tầng)"),
        building_grade=data.get("building_grade", "Tự động theo quy mô"),
        created_at=data.get("created_at", datetime.now().strftime("%Y-%m-%d %H:%M")),
        materials=materials,
        grid=grid,
        soil=soil,
        walls=walls,
        preliminary=preliminary,
        foundation_prelim_dims=fnd_prelim,
        stairwell=stairwell,
        elevator=elevator,
        basement=basement,
        planted_columns=planted_columns,
        column_layout=(dict(data.get("column_layout") or {}) if isinstance(data.get("column_layout"), dict) else {}),
        column_draw_confirmed=bool(data.get("column_draw_confirmed", False)),
        column_draw_confirmed_by_story=(dict(data.get("column_draw_confirmed_by_story") or {}) if isinstance(data.get("column_draw_confirmed_by_story"), dict) else {}),
        column_cad_locked_by_story=(dict(data.get("column_cad_locked_by_story") or {}) if isinstance(data.get("column_cad_locked_by_story"), dict) else {}),
        beam_draw_confirmed=(dict(data.get("beam_draw_confirmed") or {}) if isinstance(data.get("beam_draw_confirmed"), dict) else {}),
        beam_cad_locked_by_story=(dict(data.get("beam_cad_locked_by_story") or {}) if isinstance(data.get("beam_cad_locked_by_story"), dict) else {}),
        slab_draw_confirmed=(dict(data.get("slab_draw_confirmed") or {}) if isinstance(data.get("slab_draw_confirmed"), dict) else {}),
        slab_cad_locked_by_story=(dict(data.get("slab_cad_locked_by_story") or {}) if isinstance(data.get("slab_cad_locked_by_story"), dict) else {}),
        finishing_presets=fin_presets,
        wind_gf=float(data.get("wind_gf", 0.85)),
        analysis_mode=(
            str(data.get("analysis_mode", "2D") or "2D").upper()
            if str(data.get("analysis_mode", "2D") or "2D").upper() in ("2D", "3D")
            else "2D"
        ),
        rigid_diaphragm_3d=bool(data.get("rigid_diaphragm_3d", True)),
        enable_timoshenko_rigid_zones=bool(data.get("enable_timoshenko_rigid_zones", False)),
        rigid_zone_factor=max(0.0, min(1.0, float(data.get("rigid_zone_factor", 0.50)))),
        enable_seismic_rsa_cqc=bool(data.get("enable_seismic_rsa_cqc", False)),
        rsa_combination_rule=(
            "SRSS" if str(data.get("rsa_combination_rule", "CQC") or "CQC").upper() == "SRSS" else "CQC"
        ),
        rsa_damping_ratio=max(0.01, min(0.15, float(data.get("rsa_damping_ratio", 0.05)))),
        enable_global_stability_check=bool(data.get("enable_global_stability_check", False)),
        use_eccentric_fem_coords=bool(data.get("use_eccentric_fem_coords", False)),
        enable_short_column_fem_3d=bool(data.get("enable_short_column_fem_3d", False)),
        enable_ssi_foundation_springs=bool(data.get("enable_ssi_foundation_springs", False)),
        seismic=SeismicConfig(
            enabled=bool((data.get("seismic") or {}).get("enabled", False)),
            region_key=str((data.get("seismic") or {}).get("region_key", "TP. Hồ Chí Minh (Nội thành, Tân Phú, Thủ Đức)")),
            agR_g=float((data.get("seismic") or {}).get("agR_g", 0.0806)),
            ground_type=str((data.get("seismic") or {}).get("ground_type", "C")),
            importance_class_eq=str((data.get("seismic") or {}).get("importance_class_eq", "II")),
            ductility_class=str((data.get("seismic") or {}).get("ductility_class", "DCM")),
            behavior_factor_q=float((data.get("seismic") or {}).get("behavior_factor_q", 3.0)),
            psi_2=float((data.get("seismic") or {}).get("psi_2", 0.30)),
            phi_eq=float((data.get("seismic") or {}).get("phi_eq", 0.80)),
            drift_nu=float((data.get("seismic") or {}).get("drift_nu", 0.50)),
            drift_limit_ratio=float((data.get("seismic") or {}).get("drift_limit_ratio", 0.005)),
            eccentricity_ratio=float((data.get("seismic") or {}).get("eccentricity_ratio", 0.05)),
        ),
        wind_side_exposure=str(data.get("wind_side_exposure", "Độc lập (không che chắn)") or "Độc lập (không che chắn)"),
        wind_neighbor_height_m=max(0.0, float(data.get("wind_neighbor_height_m", 0.0) or 0.0)),
        wind_neighbor_left_height_m=(
            float(data["wind_neighbor_left_height_m"])
            if data.get("wind_neighbor_left_height_m") is not None
            else -1.0
        ),
        wind_neighbor_right_height_m=(
            float(data["wind_neighbor_right_height_m"])
            if data.get("wind_neighbor_right_height_m") is not None
            else -1.0
        ),
        wind_neighbor_one_side=str(data.get("wind_neighbor_one_side", "left") or "left"),
        parapet_height_m=float(data.get("parapet_height_m", 1.0)),
        balcony_railing_kN_m=float(data.get("balcony_railing_kN_m", 0.0)),
        use_live_load_reduction=bool(data.get("use_live_load_reduction", False)),
        special_loads=special_loads,
        stories=stories,
        steel_zamil=SteelZamilConfig.from_dict(data.get("steel_zamil")),
        steel_townhouse=SteelTownhouseConfig.from_dict(data.get("steel_townhouse")),
    )


