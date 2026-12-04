"""Các hàm dựng tờ bản vẽ DXF tách từng tầng (KC-02..KC-0N), Mặt bằng Sàn/Đà kiềng, Tầng hầm (KC-HAM) & Dầm chuyển (KC-DC)."""

import io
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import ezdxf
from ezdxf.enums import TextEntityAlignment

from models.project_model import ProjectInfo, get_effective_tie_beam_dims, get_story_slab_level_name, make_column_axis_id, make_slab_panel_id, resolve_effective_building_grade
from models.result_model import ProjectResults

logger = logging.getLogger(__name__)
from exporters.dxf_primitives import (
    _add_bar_callout_dxf,
    _add_dim_h,
    _add_dim_v,
    _add_label,
    _add_level_symbol_dxf,
    _add_rect,
    _cad_text,
    _draw_stairwell_dxf,
    _setup_layers,
)


def _draw_ground_tie_beam_plan_dxf(msp, ox: float, oy: float, info: ProjectInfo, results: ProjectResults) -> Tuple[float, float]:
    """Vẽ Mặt bằng Kết cấu Tầng 1 — Hệ Giằng móng / Đà kiềng (Cốt ±0.000) chuẩn CAD."""
    x_coords = [ox + round(v * 1000.0, 1) for v in info.grid.x_coords_m]
    y_coords = [oy + round(v * 1000.0, 1) for v in info.grid.y_coords_m]
    max_x, max_y = x_coords[-1], y_coords[-1]
    dk_b, dk_h = get_effective_tie_beam_dims(info)
    dk_en = bool(getattr(info.soil, "tie_beam_enabled", True))
    ext = 900.0

    for x, lbl in zip(x_coords, info.grid.x_labels):
        msp.add_line((x, oy - ext), (x, max_y + ext), dxfattribs={"layer": "GRID"})
        msp.add_circle((x, max_y + ext + 220.0), 220.0, dxfattribs={"layer": "GRID"})
        _add_label(msp, lbl, x, max_y + ext + 220.0, height=180.0, layer="TITLE")
    for y, lbl in zip(y_coords, info.grid.y_labels):
        msp.add_line((ox - ext, y), (max_x + ext, y), dxfattribs={"layer": "GRID"})
        msp.add_circle((ox - ext - 220.0, y), 220.0, dxfattribs={"layer": "GRID"})
        _add_label(msp, lbl, ox - ext - 220.0, y, height=180.0, layer="TITLE")

    _drew_v2 = False
    try:
        from models.substructure_model import (
            get_or_sync_substructure_config,
            resolve_substructure_beams,
            sync_foundation_depth_with_neck,
        )

        _sub_cfg_dxf = get_or_sync_substructure_config(info)
        _nh_dxf = sync_foundation_depth_with_neck(info)
        _res_dxf = resolve_substructure_beams(_sub_cfg_dxf, neck_column_height_m=_nh_dxf, level1_z_m=0.0)
        _all_sub_segs = list(_res_dxf.active_plinth_beams) + list(_res_dxf.active_tie_beams)
        if _all_sub_segs:
            _drew_v2 = True
            _drawn_keys = set()
            for _sg in _all_sub_segs:
                _ek = (_sg.edge_key, str(_sg.name))
                if _ek in _drawn_keys:
                    continue
                _drawn_keys.add(_ek)
                _dx_o = float(getattr(_sg, "dx_off_m", 0.0) or 0.0) * 1000.0
                _dy_o = float(getattr(_sg, "dy_off_m", 0.0) or 0.0) * 1000.0
                _x1 = ox + float(_sg.x1_m) * 1000.0 + _dx_o
                _y1 = oy + float(_sg.y1_m) * 1000.0 + _dy_o
                _x2 = ox + float(_sg.x2_m) * 1000.0 + _dx_o
                _y2 = oy + float(_sg.y2_m) * 1000.0 + _dy_o
                _hw = max(90.0, float(_sg.b_mm) / 2.0)
                _lay_seg = "TIE_BEAM" if str(_sg.name).upper().startswith("DK") else "SEC_BEAM"
                if abs(_y2 - _y1) <= 1.0:
                    msp.add_line((_x1, _y1 - _hw), (_x2, _y2 - _hw), dxfattribs={"layer": _lay_seg})
                    msp.add_line((_x1, _y1 + _hw), (_x2, _y2 + _hw), dxfattribs={"layer": _lay_seg})
                    _add_label(
                        msp,
                        f"{_sg.name} ({_sg.b_mm}x{_sg.h_mm})",
                        0.5 * (_x1 + _x2),
                        _y1 + _hw + 210.0,
                        height=105.0,
                        layer=_lay_seg,
                    )
                else:
                    msp.add_line((_x1 - _hw, _y1), (_x2 - _hw, _y2), dxfattribs={"layer": _lay_seg})
                    msp.add_line((_x1 + _hw, _y1), (_x2 + _hw, _y2), dxfattribs={"layer": _lay_seg})
                    _add_label(
                        msp,
                        f"{_sg.name} ({_sg.b_mm}x{_sg.h_mm})",
                        _x1 - _hw - 210.0,
                        0.5 * (_y1 + _y2),
                        height=105.0,
                        layer=_lay_seg,
                        rotation=90.0,
                    )
    except Exception:
        _drew_v2 = False

    if (not _drew_v2) and dk_en:
        hw = max(90.0, dk_b / 2.0)
        for iy, y in enumerate(y_coords):
            msp.add_line((ox, y - hw), (max_x, y - hw), dxfattribs={"layer": "TIE_BEAM"})
            msp.add_line((ox, y + hw), (max_x, y + hw), dxfattribs={"layer": "TIE_BEAM"})
            _add_label(msp, f"DK-{info.grid.y_labels[iy]} ({dk_b}x{dk_h})", 0.5 * (ox + max_x), y + hw + 210.0, height=110.0, layer="TIE_BEAM")
        for ix, x in enumerate(x_coords):
            msp.add_line((x - hw, oy), (x - hw, max_y), dxfattribs={"layer": "TIE_BEAM"})
            msp.add_line((x + hw, oy), (x + hw, max_y), dxfattribs={"layer": "TIE_BEAM"})

    from core.geometry.layout_resolver import resolve_column_placement

    t1 = info.stories[0] if info.stories else None
    _has_bm_gtb = bool(getattr(getattr(info, "basement", None), "enabled", False))
    _base_sidx = -1 if _has_bm_gtb else 0
    for x, xl in zip(x_coords, info.grid.x_labels):
        for y, yl in zip(y_coords, info.grid.y_labels):
            ax = make_column_axis_id(xl, yl)
            if hasattr(info, "is_column_active") and not info.is_column_active(ax, story_index=_base_sidx):
                continue
            if _has_bm_gtb and hasattr(info, "get_basement_column_section_mm"):
                cb, ch = info.get_basement_column_section_mm(ax)
            else:
                cb, ch = info.get_column_section_mm(t1, ax) if t1 else (200, 300)
            pl_c = resolve_column_placement(info, ax, int(cb), int(ch), use_eccentric=True, story_index=_base_sidx)
            _add_rect(
                msp,
                ox + round(pl_c["x0_m"] * 1000.0, 1),
                oy + round(pl_c["y0_m"] * 1000.0, 1),
                ox + round(pl_c["x1_m"] * 1000.0, 1),
                oy + round(pl_c["y1_m"] * 1000.0, 1),
                "REBAR",
            )

    for i in range(len(info.grid.x_spans_m)):
        _add_dim_h(msp, x_coords[i], x_coords[i + 1], oy - 550.0, oy - 120.0, tick=65.0, txt_h=120.0)
    for j in range(len(info.grid.y_spans_m)):
        _add_dim_v(msp, y_coords[j], y_coords[j + 1], max_x + 550.0, max_x + 120.0, tick=65.0, txt_h=120.0)

    dk_cnt = int(getattr(info.soil, "tie_beam_rebar_count", 4) or 4)
    dk_d = int(getattr(info.soil, "tie_beam_rebar_diam_mm", 16) or 16)
    if getattr(results, "tie_beam_results", None):
        sample_dk = results.tie_beam_results[0]
        dk_rebar_note = f"GOI: {sample_dk['top_left']['rebar_label']} | NHIP: {sample_dk['bot_mid']['rebar_label']} | DAI: {sample_dk['shear']['label']}"
    else:
        dk_rebar_note = f"THEP DOC: {dk_cnt}D{dk_d} | DAI D8a150"

    _sub_r_gtb = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"is_basement": False}
    _is_bm_gtb = bool(_sub_r_gtb.get("is_basement", False))
    _s1_note = "SAN NAP HAM +-0.000: SAN BTCT CHIU LUC (2 LOP D10a150)" if _is_bm_gtb else "SAN TANG 1: NEN BTCT CAU TAO (1 LOP D8a200)"
    try:
        from core.boq.concrete_boq import get_ground_slab_boq_details

        _gs_dxf = get_ground_slab_boq_details(info)
        if not _gs_dxf.get("has_ground_slab"):
            _s1_note = "SAN TANG 1: KHONG BO TRI SAN BTCT"
        elif _gs_dxf.get("is_structural"):
            _s1_note = (
                "SAN NAP HAM +-0.000: SAN BTCT CHIU LUC (2 LOP D10a150)"
                if _is_bm_gtb
                else "SAN TANG 1: SAN CHIU LUC TREN DA KIENG (2 LOP D10a150)"
            )
    except Exception as exc:
        logger.warning("Không thể đồng bộ ghi chú Sàn Tầng 1 trên mặt bằng đà kiềng DXF: %s", exc)

    _gtb_title = (
        f"1B. MAT BANG COT +-0.000 - HE DAM NAP HAM / DA KIENG ({dk_b}x{dk_h})"
        if _is_bm_gtb
        else f"1B. MAT BANG TANG 1 - HE GIANG MONG / DA KIENG +-0.000 ({dk_b}x{dk_h})"
    )
    _add_label(msp, _gtb_title, 0.5 * (ox + max_x), oy - 1150.0, height=180.0, layer="TITLE")
    _add_label(msp, f"{dk_rebar_note} | {_s1_note}", 0.5 * (ox + max_x), oy - 1450.0, height=110.0, layer="TEXT")
    return max_x + ext + 1200.0, oy - 1700.0


def _draw_slab_rebar_plan_dxf(
    msp,
    ox: float,
    oy: float,
    info: ProjectInfo,
    results: ProjectResults,
    story_index: int = 0,
    title_override: Optional[str] = None,
) -> Tuple[float, float]:
    """Vẽ Mặt bằng bố trí cốt thép Sàn theo từng tầng cụ thể (thép lớp dưới, mũ gối L/4, lỗ thang & GC 2Ø12)."""
    x_coords = [ox + round(v * 1000.0, 1) for v in info.grid.x_coords_m]
    y_coords = [oy + round(v * 1000.0, 1) for v in info.grid.y_coords_m]
    max_x, max_y = x_coords[-1], y_coords[-1]
    s_idx = max(0, min(int(story_index), len(info.stories) - 1)) if info.stories else 0
    story = info.stories[s_idx] if info.stories else None
    slab_lvl = get_story_slab_level_name(info.stories, s_idx) if info.stories else "TANG 2"

    res_map: Dict[str, Dict[str, Any]] = {}
    for r in results.slab_results or []:
        if r.get("story_name") == slab_lvl:
            res_map[str(r.get("panel_id", ""))] = r
    if not res_map and story is not None:
        for r in results.slab_results or []:
            if r.get("story_name") == story.name:
                res_map[str(r.get("panel_id", ""))] = r

    ext = 900.0
    for x, lbl in zip(x_coords, info.grid.x_labels):
        msp.add_line((x, oy - ext), (x, max_y + ext), dxfattribs={"layer": "GRID"})
        msp.add_circle((x, max_y + ext + 220.0), 220.0, dxfattribs={"layer": "GRID"})
        _add_label(msp, lbl, x, max_y + ext + 220.0, height=180.0, layer="TITLE")
    for y, lbl in zip(y_coords, info.grid.y_labels):
        msp.add_line((ox - ext, y), (max_x + ext, y), dxfattribs={"layer": "GRID"})
        msp.add_circle((ox - ext - 220.0, y), 220.0, dxfattribs={"layer": "GRID"})
        _add_label(msp, lbl, ox - ext - 220.0, y, height=180.0, layer="TITLE")

    main_c, roof_c = 0, 0
    for ix, lx_m in enumerate(info.grid.x_spans_m):
        for iy, ly_m in enumerate(info.grid.y_spans_m):
            x0, x1 = x_coords[ix], x_coords[ix + 1]
            y0, y1 = y_coords[iy], y_coords[iy + 1]
            _add_rect(msp, x0, y0, x1, y1, "CONCRETE")
            mode = info.get_bay_mode(story, ix, iy) if story else "Sàn chính"
            sw_geom = info.analyze_bay_stairwell_geometry(s_idx, ix, iy) if story else {"is_full_opening": mode in ("Trống", "Cầu thang"), "sw_rect": None, "rem_rect": None, "free_edges": []}
            if sw_geom["is_full_opening"] or mode in ("Trống", "Cầu thang"):
                msp.add_line((x0, y0), (x1, y1), dxfattribs={"layer": "STAIR"})
                msp.add_line((x0, y1), (x1, y0), dxfattribs={"layer": "STAIR"})
                lbl_op = "CAU THANG" if (mode == "Cầu thang" or sw_geom.get("sw_rect") is not None) else mode.upper()
                _add_label(msp, lbl_op, 0.5 * (x0 + x1), 0.5 * (y0 + y1), height=130.0, layer="STAIR")
                continue

            if mode == "Sân thượng":
                roof_c += 1
                pid = make_slab_panel_id(mode, roof_c)
            else:
                main_c += 1
                pid = make_slab_panel_id(mode, main_c)
            rec = res_map.get(pid)
            bx_lbl = rec["bot_short"]["label"] if rec else "D10a150"
            by_lbl = rec["bot_long"]["label"] if rec else "D10a200"
            tx_lbl = rec["top_short"]["label"] if rec else "D10a150"
            h_s = int(rec.get("thickness_mm", rec.get("h_mm", info.preliminary.slab_h_mm))) if rec else int(info.preliminary.slab_h_mm)

            # Vẽ lỗ cầu thang bán phần & thanh gia cường mép 2D12 nếu có
            sw_rect = sw_geom.get("sw_rect")
            sx0, sy0, sx1, sy1 = x0, y0, x1, y1
            if sw_rect is not None:
                rx0 = ox + round(sw_rect[0] * 1000.0, 1)
                ry0 = oy + round(sw_rect[1] * 1000.0, 1)
                rx1 = ox + round(sw_rect[2] * 1000.0, 1)
                ry1 = oy + round(sw_rect[3] * 1000.0, 1)
                _add_rect(msp, rx0, ry0, rx1, ry1, "STAIR")
                msp.add_line((rx0, ry0), (rx1, ry1), dxfattribs={"layer": "STAIR"})
                msp.add_line((rx0, ry1), (rx1, ry0), dxfattribs={"layer": "STAIR"})
                _add_label(msp, "O THANG (GC 2D12)", 0.5 * (rx0 + rx1), 0.5 * (ry0 + ry1), height=100.0, layer="STAIR")
                for fe in sw_geom.get("free_edges") or []:
                    if fe["orientation"] == "Y":
                        gx = ox + round((fe["x0"] + 0.07 * float(fe["outward_dir"])) * 1000.0, 1)
                        gy0 = max(oy, oy + round((fe["y0"] - 0.45) * 1000.0, 1))
                        gy1 = min(max_y, oy + round((fe["y1"] + 0.45) * 1000.0, 1))
                        msp.add_line((gx, gy0), (gx, gy1), dxfattribs={"layer": "REBAR_EXTRA"})
                    else:
                        gy = oy + round((fe["y0"] + 0.07 * float(fe["outward_dir"])) * 1000.0, 1)
                        gx0 = max(ox, ox + round((fe["x0"] - 0.45) * 1000.0, 1))
                        gx1 = min(max_x, ox + round((fe["x1"] + 0.45) * 1000.0, 1))
                        msp.add_line((gx0, gy), (gx1, gy), dxfattribs={"layer": "REBAR_EXTRA"})
                rem_r = sw_geom.get("rem_rect")
                if rem_r is not None:
                    sx0 = ox + round(rem_r[0] * 1000.0, 1)
                    sy0 = oy + round(rem_r[1] * 1000.0, 1)
                    sx1 = ox + round(rem_r[2] * 1000.0, 1)
                    sy1 = oy + round(rem_r[3] * 1000.0, 1)

            cx, cy = 0.5 * (sx0 + sx1), 0.5 * (sy0 + sy1)
            lx_mm, ly_mm = max(400.0, sx1 - sx0), max(400.0, sy1 - sy0)
            # Thanh lớp dưới phương X & Y vẽ gọn trong vùng bản sàn còn lại
            msp.add_line((sx0 + min(180.0, 0.12 * lx_mm), cy - 160.0), (sx1 - min(180.0, 0.12 * lx_mm), cy - 160.0), dxfattribs={"layer": "SLAB_REBAR"})
            msp.add_line((cx - 160.0, sy0 + min(180.0, 0.12 * ly_mm)), (cx - 160.0, sy1 - min(180.0, 0.12 * ly_mm)), dxfattribs={"layer": "SLAB_REBAR"})
            # Mũ gối lớp trên L/4 (chỉ đặt tại các biên bản sàn không tiếp giáp lỗ mở)
            cap_x, cap_y = lx_mm * 0.25, ly_mm * 0.25
            if abs(sx0 - x0) <= 50.0:
                msp.add_lwpolyline([(sx0, cy + 200.0), (sx0 + cap_x, cy + 200.0), (sx0 + cap_x, cy + 120.0)], dxfattribs={"layer": "REBAR_EXTRA"})
            if abs(sx1 - x1) <= 50.0:
                msp.add_lwpolyline([(sx1, cy + 200.0), (sx1 - cap_x, cy + 200.0), (sx1 - cap_x, cy + 120.0)], dxfattribs={"layer": "REBAR_EXTRA"})
            if abs(sy0 - y0) <= 50.0:
                msp.add_lwpolyline([(cx + 220.0, sy0), (cx + 220.0, sy0 + cap_y), (cx + 140.0, sy0 + cap_y)], dxfattribs={"layer": "REBAR_EXTRA"})
            if abs(sy1 - y1) <= 50.0:
                msp.add_lwpolyline([(cx + 220.0, sy1), (cx + 220.0, sy1 - cap_y), (cx + 140.0, sy1 - cap_y)], dxfattribs={"layer": "REBAR_EXTRA"})

            _add_label(msp, f"{pid} (h={h_s})", cx, cy + 40.0, height=110.0, layer="TITLE")
            _add_label(msp, f"Duoi: {bx_lbl} / {by_lbl}", cx, cy - 280.0, height=85.0, layer="SLAB_REBAR")
            _add_label(msp, f"Mu L/4: {tx_lbl}", cx, cy + 320.0, height=85.0, layer="REBAR_EXTRA")

    for i in range(len(info.grid.x_spans_m)):
        _add_dim_h(msp, x_coords[i], x_coords[i + 1], oy - 550.0, oy - 120.0, tick=65.0, txt_h=120.0)
    for j in range(len(info.grid.y_spans_m)):
        _add_dim_v(msp, y_coords[j], y_coords[j + 1], max_x + 550.0, max_x + 120.0, tick=65.0, txt_h=120.0)

    plan_title = title_override or f"1C. MAT BANG BO TRI COT THEP SAN DIEN HINH ({slab_lvl})"
    rrc_mm_sl = 0.0
    fc_mm_sl = 0.0
    if story is not None:
        fc_mm_sl = max(0.0, float(story.front_cantilever_m)) * 1000.0
        rc_mm = max(0.0, float(story.rear_cantilever_m)) * 1000.0
        lc_mm = max(0.0, float(getattr(story, "left_cantilever_m", 0.0) or 0.0)) * 1000.0
        rrc_mm_sl = max(0.0, float(getattr(story, "right_cantilever_m", 0.0) or 0.0)) * 1000.0
        if fc_mm_sl > 10.0:
            _add_rect(msp, ox, oy - fc_mm_sl, max_x, oy, "CONCRETE")
            msp.add_line((ox + 160.0, oy - 0.5 * fc_mm_sl), (max_x - 160.0, oy - 0.5 * fc_mm_sl), dxfattribs={"layer": "REBAR_EXTRA"})
            _add_label(msp, f"BC TRUOC ({int(round(fc_mm_sl))}) - THEP MU D10a120", 0.5 * (ox + max_x), oy - 0.5 * fc_mm_sl, height=90.0, layer="REBAR_EXTRA")
        if rc_mm > 10.0:
            _add_rect(msp, ox, max_y, max_x, max_y + rc_mm, "CONCRETE")
            msp.add_line((ox + 160.0, max_y + 0.5 * rc_mm), (max_x - 160.0, max_y + 0.5 * rc_mm), dxfattribs={"layer": "REBAR_EXTRA"})
            _add_label(msp, f"BC SAU ({int(round(rc_mm))}) - THEP MU D10a120", 0.5 * (ox + max_x), max_y + 0.5 * rc_mm, height=90.0, layer="REBAR_EXTRA")
        if lc_mm > 10.0:
            _add_rect(msp, ox - lc_mm, oy, ox, max_y, "CONCRETE")
            msp.add_line((ox - 0.5 * lc_mm, oy + 160.0), (ox - 0.5 * lc_mm, max_y - 160.0), dxfattribs={"layer": "REBAR_EXTRA"})
            _add_label(msp, f"BC TRAI ({int(round(lc_mm))}) - MU D10a120", ox - 0.5 * lc_mm, 0.5 * (oy + max_y), height=85.0, layer="REBAR_EXTRA", rotation=90.0)
        if rrc_mm_sl > 10.0:
            _add_rect(msp, max_x, oy, max_x + rrc_mm_sl, max_y, "CONCRETE")
            msp.add_line((max_x + 0.5 * rrc_mm_sl, oy + 160.0), (max_x + 0.5 * rrc_mm_sl, max_y - 160.0), dxfattribs={"layer": "REBAR_EXTRA"})
            _add_label(msp, f"BC PHAI ({int(round(rrc_mm_sl))}) - MU D10a120", max_x + 0.5 * rrc_mm_sl, 0.5 * (oy + max_y), height=85.0, layer="REBAR_EXTRA", rotation=90.0)
        for _op in getattr(story, "slab_openings", None) or []:
            _ox0 = ox + float(_op.get("x0_m", 0.0) if isinstance(_op, dict) else getattr(_op, "x0_m", 0.0)) * 1000.0
            _oy0 = oy + float(_op.get("y0_m", 0.0) if isinstance(_op, dict) else getattr(_op, "y0_m", 0.0)) * 1000.0
            _ox1 = ox + float(_op.get("x1_m", 0.0) if isinstance(_op, dict) else getattr(_op, "x1_m", 0.0)) * 1000.0
            _oy1 = oy + float(_op.get("y1_m", 0.0) if isinstance(_op, dict) else getattr(_op, "y1_m", 0.0)) * 1000.0
            if _ox1 > _ox0 + 50.0 and _oy1 > _oy0 + 50.0:
                _add_rect(msp, _ox0, _oy0, _ox1, _oy1, "STAIR")
                msp.add_line((_ox0, _oy0), (_ox1, _oy1), dxfattribs={"layer": "STAIR"})
                msp.add_line((_ox0, _oy1), (_ox1, _oy0), dxfattribs={"layer": "STAIR"})
                _add_label(msp, "GIENG TROI (GC 2D12)", 0.5 * (_ox0 + _ox1), 0.5 * (_oy0 + _oy1), height=80.0, layer="REBAR_EXTRA")
    y_bot_sl = oy - fc_mm_sl
    _add_label(msp, plan_title, 0.5 * (ox + max_x), y_bot_sl - 1150.0, height=180.0, layer="TITLE")
    _add_label(msp, "LOP BAO VE a0=20mm | MU GOI CAT L/4 | THEP PHAN BO MU D8a200 | NOI CHONG >= 40d", 0.5 * (ox + max_x), y_bot_sl - 1450.0, height=105.0, layer="TEXT")
    return max_x + rrc_mm_sl + ext + 1200.0, y_bot_sl - 1700.0


def _draw_general_notes_dxf(msp, ox: float, oy: float, info: ProjectInfo) -> float:
    """Vẽ bảng Ghi chú Kỹ thuật Thi công BTCT chuẩn TCVN 5574:2018 & TCVN 4453:1995."""
    notes = [
        "GHI CHU KY THUAT THI CONG KET CAU BTCT (TCVN 5574:2018 & TCVN 4453:1995):",
        f"1. VAT LIEU: Be tong ket cau {info.materials.concrete_grade}, BT lot {info.materials.lean_concrete_grade} day 100mm; Thep chu {info.materials.main_rebar_grade}, San {info.materials.slab_rebar_grade}, Dai {info.materials.stirrup_rebar_grade}.",
        "2. LOP BE TONG BAO VE a0: San/Thang >= 20mm; Dam >= 25mm; Cot >= 30mm; Mong/Giang mong >= 40-50mm (70mm neu khong co BT lot).",
        "3. NOI CHONG & NEO THEP: Chieu dai noi chong >= 40d (vung keo) / 30d (vung nen); khong noi qua 50% so thanh tai 1 mat cat.",
        "4. VI TRI NOI THEP DAM: Thep tren noi o giua nhip (L/2); thep duoi noi o vung goi (<= L/4). Cot noi ngoai vung khop deo H/6.",
        "5. COT DAI: Be moc 135 do (dai >= 10d va >= 75mm), tang cuong dai day a100 tai vung goi L/4 dam, H/6 dau cot va trong nut khung.",
        "6. DON VI KICH THUOC TREN BAN VE LA MILIMET (mm), CAO DO LA MET (m). KIEM TRA DOI CHIEU BAN VE KIEN TRUC TRUOC KHI THI CONG.",
        "7. MO HINH PHAN TICH: HO TRO KHUNG PHANG 2D X-Y VA KHUNG KHONG GIAN 3D (SAN CUNG RIGID DIAPHRAGM); KIEM TRA LECH TAM RANH DAT.",
    ]
    if getattr(info, "basement", None) is not None and info.basement.enabled:
        notes.append(
            f"8. TANG HAM / BAN HAM: BE TONG CHONG THAM >= W8, DAT BANG CAN NUOC PVC TAI MACH NGUNG VACH-DAY; SAN NAP HAM +-0.000 CHIU LUC."
        )
    if getattr(info, "stairwell", None) is not None and info.stairwell.enabled:
        notes.append(
            "9. COT NGAN CHIEU NGHI CAU THANG: THAT DAI DAY a100 SUOT CHIEU CAO THAN COT BIEN OM DAM CHIEU NGHI (KHUYNH DAI CAT 1.5V)."
        )
    if getattr(info, "elevator", None) is not None and info.elevator.enabled and str(getattr(info.elevator, "shaft_type", "") or "") == "vach_btct":
        notes.append(
            "10. LOI VACH THANG MAY BTCT: THI CONG DONG BO TOAN KHOI VOI HE DAM-SAN; DAM BAO NEO THEP VACH VAO HO PIT & DAM DINH."
        )
    w_box = 7800.0
    rh = 240.0
    h_box = rh * len(notes) + 220.0
    _add_rect(msp, ox, oy - h_box, ox + w_box, oy, "TITLEBLOCK")
    for idx, line in enumerate(notes):
        lay = "TITLE" if idx == 0 else "TEXT"
        h_t = 125.0 if idx == 0 else 95.0
        _add_label(msp, line, ox + 160.0, oy - 160.0 - idx * rh, height=h_t, layer=lay, align=TextEntityAlignment.MIDDLE_LEFT)
    return oy - h_box


def _draw_story_framing_plan_dxf(
    msp,
    ox: float,
    oy: float,
    info: ProjectInfo,
    story_index: int,
) -> Tuple[float, float]:
    """Vẽ Mặt bằng Kết cấu riêng từng tầng (Cột, Dầm chính/dọc/DP đúng tiết diện tầng, Ban công & Ô thang)."""
    info.ensure_story_layouts()
    s_idx = max(0, min(int(story_index), len(info.stories) - 1)) if info.stories else 0
    story = info.stories[s_idx] if info.stories else None
    slab_lvl = get_story_slab_level_name(info.stories, s_idx) if info.stories else "TANG 2"
    elev_top_m = sum(float(s.height_m) for s in info.stories[: s_idx + 1]) if info.stories else 3.4

    x_coords = [ox + round(v * 1000.0, 1) for v in info.grid.x_coords_m]
    y_coords = [oy + round(v * 1000.0, 1) for v in info.grid.y_coords_m]
    max_x, max_y = x_coords[-1], y_coords[-1]
    fc_mm = max(0.0, float(story.front_cantilever_m)) * 1000.0 if story else 0.0
    rc_mm = max(0.0, float(story.rear_cantilever_m)) * 1000.0 if story else 0.0
    lc_mm = max(0.0, float(getattr(story, "left_cantilever_m", 0.0) or 0.0)) * 1000.0 if story else 0.0
    rrc_mm = max(0.0, float(getattr(story, "right_cantilever_m", 0.0) or 0.0)) * 1000.0 if story else 0.0
    x_min_s = ox - lc_mm
    x_max_s = max_x + rrc_mm
    y_min_s = oy - fc_mm
    y_max_s = max_y + rc_mm
    ext = 900.0

    for x, lbl in zip(x_coords, info.grid.x_labels):
        msp.add_line((x, y_min_s - ext), (x, y_max_s + ext), dxfattribs={"layer": "GRID"})
        msp.add_circle((x, y_max_s + ext + 220.0), 220.0, dxfattribs={"layer": "GRID"})
        _add_label(msp, lbl, x, y_max_s + ext + 220.0, height=180.0, layer="TITLE")
    for y, lbl in zip(y_coords, info.grid.y_labels):
        msp.add_line((x_min_s - ext, y), (x_max_s + ext, y), dxfattribs={"layer": "GRID"})
        msp.add_circle((x_min_s - ext - 220.0, y), 220.0, dxfattribs={"layer": "GRID"})
        _add_label(msp, lbl, x_min_s - ext - 220.0, y, height=180.0, layer="TITLE")

    # Dầm theo đúng danh sách active của tầng & căn biên SSOT (cả dầm lưới & dầm phụ DP)
    from core.geometry.layout_resolver import resolve_beam_placement, resolve_column_placement

    if story is not None:
        for bm in story.beams:
            if not bm.active:
                continue
            pl_b = resolve_beam_placement(
                info,
                float(bm.x1_m),
                float(bm.y1_m),
                float(bm.x2_m),
                float(bm.y2_m),
                b_mm=int(bm.b_mm or 200),
                position_role=str(getattr(bm, "position_role", "") or ""),
                is_secondary=bool(bm.is_secondary),
            )
            x1 = ox + round(pl_b["x1_m"] * 1000.0, 1)
            y1 = oy + round(pl_b["y1_m"] * 1000.0, 1)
            x2 = ox + round(pl_b["x2_m"] * 1000.0, 1)
            y2 = oy + round(pl_b["y2_m"] * 1000.0, 1)
            bx0, by0, bx1, by1 = [round(v * 1000.0, 1) for v in pl_b["bbox_2d"]]
            hw = max(75.0, float(bm.b_mm or 200) / 2.0)
            lay = "SEC_BEAM" if bm.is_secondary else "CONCRETE"
            if pl_b["orientation"] == "X":
                msp.add_line((ox + bx0, oy + by0), (ox + bx1, oy + by0), dxfattribs={"layer": lay})
                msp.add_line((ox + bx0, oy + by1), (ox + bx1, oy + by1), dxfattribs={"layer": lay})
                _add_label(msp, f"{bm.label} ({bm.b_mm}x{bm.h_mm})", 0.5 * (x1 + x2), oy + by1 + 170.0, height=95.0, layer=lay)
            else:
                msp.add_line((ox + bx0, oy + by0), (ox + bx0, oy + by1), dxfattribs={"layer": lay})
                msp.add_line((ox + bx1, oy + by0), (ox + bx1, oy + by1), dxfattribs={"layer": lay})
                _add_label(msp, f"{bm.label} ({bm.b_mm}x{bm.h_mm})", ox + bx0 - 170.0, 0.5 * (y1 + y2), height=95.0, layer=lay, rotation=90.0)

        if fc_mm > 10.0:
            _add_rect(msp, ox, oy - fc_mm, max_x, oy, "CONCRETE")
            _add_label(msp, f"BAN CONG TRUOC ({int(round(fc_mm))})", 0.5 * (ox + max_x), oy - 0.5 * fc_mm, height=110.0)
        if rc_mm > 10.0:
            _add_rect(msp, ox, max_y, max_x, max_y + rc_mm, "CONCRETE")
            _add_label(msp, f"BAN CONG SAU ({int(round(rc_mm))})", 0.5 * (ox + max_x), max_y + 0.5 * rc_mm, height=110.0)
        if lc_mm > 10.0:
            _add_rect(msp, ox - lc_mm, oy, ox, max_y, "CONCRETE")
            _add_label(msp, f"BAN CONG TRAI ({int(round(lc_mm))})", ox - 0.5 * lc_mm, 0.5 * (oy + max_y), height=100.0, rotation=90.0)
        if rrc_mm > 10.0:
            _add_rect(msp, max_x, oy, max_x + rrc_mm, max_y, "CONCRETE")
            _add_label(msp, f"BAN CONG PHAI ({int(round(rrc_mm))})", max_x + 0.5 * rrc_mm, 0.5 * (oy + max_y), height=100.0, rotation=90.0)

        for _op in getattr(story, "slab_openings", None) or []:
            _ox0 = ox + float(_op.get("x0_m", 0.0) if isinstance(_op, dict) else getattr(_op, "x0_m", 0.0)) * 1000.0
            _oy0 = oy + float(_op.get("y0_m", 0.0) if isinstance(_op, dict) else getattr(_op, "y0_m", 0.0)) * 1000.0
            _ox1 = ox + float(_op.get("x1_m", 0.0) if isinstance(_op, dict) else getattr(_op, "x1_m", 0.0)) * 1000.0
            _oy1 = oy + float(_op.get("y1_m", 0.0) if isinstance(_op, dict) else getattr(_op, "y1_m", 0.0)) * 1000.0
            if _ox1 > _ox0 + 50.0 and _oy1 > _oy0 + 50.0:
                _add_rect(msp, _ox0, _oy0, _ox1, _oy1, "STAIR")
                msp.add_line((_ox0, _oy0), (_ox1, _oy1), dxfattribs={"layer": "STAIR"})
                msp.add_line((_ox0, _oy1), (_ox1, _oy0), dxfattribs={"layer": "STAIR"})
                _olbl = str((_op.get("label", "GIENG TROI") if isinstance(_op, dict) else getattr(_op, "label", "GIENG TROI")) or "GIENG TROI")
                _add_label(msp, _olbl, 0.5 * (_ox0 + _ox1), 0.5 * (_oy0 + _oy1), height=90.0, layer="STAIR")

        sw = info.stairwell
        if sw.enabled:
            sw_rect = info.get_stairwell_rect_in_bay(s_idx, sw.bay_ix, sw.bay_iy)
            if sw_rect is not None:
                _draw_stairwell_dxf(
                    msp,
                    ox + sw_rect[0] * 1000.0,
                    oy + sw_rect[1] * 1000.0,
                    ox + sw_rect[2] * 1000.0,
                    oy + sw_rect[3] * 1000.0,
                    sw.span_direction,
                    int(sw.waist_mm),
                    getattr(sw, "stair_type_code", "2_ve_chu_U"),
                )

        if getattr(info, "elevator", None) is not None and info.elevator.enabled:
            ev_rs = info.get_elevator_rect_in_bay(s_idx)
            if ev_rs is not None:
                ex0, ey0 = ox + ev_rs[0] * 1000.0, oy + ev_rs[1] * 1000.0
                ex1, ey1 = ox + ev_rs[2] * 1000.0, oy + ev_rs[3] * 1000.0
                _add_rect(msp, ex0, ey0, ex1, ey1, "STAIR")
                msp.add_line((ex0, ey0), (ex1, ey1), dxfattribs={"layer": "STAIR"})
                msp.add_line((ex0, ey1), (ex1, ey0), dxfattribs={"layer": "STAIR"})
                _add_label(msp, f"THANG MAY {info.elevator.capacity_kg}KG", 0.5 * (ex0 + ex1), 0.5 * (ey0 + ey1), height=95.0, layer="TITLE")

        for x, xl in zip(x_coords, info.grid.x_labels):
            for y, yl in zip(y_coords, info.grid.y_labels):
                ax = make_column_axis_id(xl, yl)
                if hasattr(info, "is_column_active") and not info.is_column_active(ax, story_index=s_idx):
                    continue
                cb, ch = info.get_column_section_mm(story, ax)
                pl_c = resolve_column_placement(info, ax, int(cb), int(ch), use_eccentric=True, story_index=s_idx)
                cx0 = ox + round(pl_c["x0_m"] * 1000.0, 1)
                cy0 = oy + round(pl_c["y0_m"] * 1000.0, 1)
                cx1 = ox + round(pl_c["x1_m"] * 1000.0, 1)
                cy1 = oy + round(pl_c["y1_m"] * 1000.0, 1)
                _add_rect(msp, cx0, cy0, cx1, cy1, "REBAR")
                _add_label(msp, f"C{ax}({cb}x{ch})", cx1 + 180.0, cy0 - 110.0, height=75.0, layer="TEXT")

    for i in range(len(info.grid.x_spans_m)):
        _add_dim_h(msp, x_coords[i], x_coords[i + 1], y_min_s - 550.0, y_min_s - 120.0, tick=65.0, txt_h=115.0)
    for j in range(len(info.grid.y_spans_m)):
        _add_dim_v(msp, y_coords[j], y_coords[j + 1], x_max_s + 550.0, x_max_s + 120.0, tick=65.0, txt_h=115.0)

    _add_label(msp, f"MAT BANG KET CAU {slab_lvl.upper()} (COT +{elev_top_m:.3f}M)", 0.5 * (ox + max_x), y_min_s - 1150.0, height=175.0, layer="TITLE")
    _add_label(msp, f"COT-DAM-SAN THEO DUNG TANG | H_TANG={float(story.height_m) if story else 3.4:.2f}M", 0.5 * (ox + max_x), y_min_s - 1450.0, height=105.0, layer="TEXT")
    return x_max_s + ext + 1200.0, y_min_s - 1700.0


def _draw_bbs_detail_table_dxf(
    msp,
    ox: float,
    oy: float,
    bbs_items: List[Any],
    max_rows: int = 36,
) -> Tuple[float, float]:
    """Vẽ Bảng Thống kê Số hiệu thép chi tiết (BBS theo SH1, SH2...) trực tiếp trên bản vẽ CAD."""
    from exporters.dxf_shop_drawings import draw_rebar_shape_mini_dxf

    col_ws = [680.0, 1650.0, 2250.0, 1050.0, 600.0, 980.0, 860.0, 1050.0, 1020.0]
    tot_w = sum(col_ws)
    row_h = 310.0
    headers = ["SH", "CAU KIEN", "VI TRI", "HINH DANG", "DK", "DAI (MM)", "SL THANH", "TONG DAI (M)", "KL (KG)"]
    _add_label(
        msp,
        f"BANG THONG KE SO HIEU COT THEP CHI TIET (BBS - {len(bbs_items)} SO HIEU SH)",
        ox + tot_w / 2.0,
        oy + 220.0,
        height=165.0,
        layer="TITLE",
    )
    def _row(y_t: float, vals: List[str], lay: str = 'TEXT') -> None:
        cx = ox
        for wc, v in zip(col_ws, vals):
            _add_rect(msp, cx, y_t - row_h, cx + wc, y_t, "TITLEBLOCK")
            _add_label(msp, v, cx + wc / 2.0, y_t - row_h / 2.0, height=92.0, layer=lay)
            cx += wc

    cy = oy
    _row(cy, headers, "TITLE")
    cy -= row_h
    shown = list(bbs_items[:max_rows])
    for it in shown:
        n_tot_bars = int(getattr(it, "bars_per_element", 0) or 0) * int(getattr(it, "num_elements", 1) or 1)
        len_mm = int(getattr(it, "developed_length_mm", 0) or 0)
        tot_len_m = float(getattr(it, "total_length_m", (n_tot_bars * len_mm) / 1000.0) or 0.0)
        tot_kg = float(getattr(it, "total_weight_kg", 0.0) or 0.0)
        _row(
            cy,
            [
                str(getattr(it, "mark", "")),
                str(getattr(it, "element_name", ""))[:20],
                str(getattr(it, "position_note", ""))[:28],
                "",
                f"D{int(getattr(it, 'diameter_mm', 0) or 0)}",
                f"{len_mm}",
                f"{n_tot_bars}",
                f"{tot_len_m:.1f}",
                f"{tot_kg:.1f}",
            ],
        )
        shape_x0 = ox + sum(col_ws[:3])
        draw_rebar_shape_mini_dxf(msp, shape_x0, cy - row_h / 2.0, col_ws[3], row_h, str(getattr(it, "shape_code", "STRAIGHT")))
        cy -= row_h
    if len(bbs_items) > len(shown):
        rest = bbs_items[len(shown):]
        rest_kg = sum(float(getattr(x, "total_weight_kg", 0.0) or 0.0) for x in rest)
        _row(
            cy,
            ["...", f"+{len(rest)} SH KHAC", "XEM FULL TRONG FILE EXCEL BBS", "-", "-", "-", "-", "-", f"{rest_kg:.1f}"],
            "TITLE",
        )
        cy -= row_h
    return ox + tot_w, cy


def _draw_title_block_dxf(
    msp,
    x_min: float,
    y_min: float,
    x_max: float,
    y_max: float,
    info: ProjectInfo,
    sheet_code: str = "KC-01",
    sheet_title: str = "TOAN BO KET CAU",
    paper_size: str = "A3",
    scale_label: str = "1:50",
) -> None:
    """Vẽ khung viền bản vẽ kỹ thuật (A3/A2) & Khung tên chuẩn Nguyễn Gia ở góc dưới phải."""
    _add_rect(msp, x_min, y_min, x_max, y_max, "TITLEBLOCK")
    _add_rect(msp, x_min + 220.0, y_min + 220.0, x_max - 220.0, y_max - 220.0, "TITLEBLOCK")

    tb_w = min(8400.0, max(5400.0, (x_max - x_min) * 0.36))
    tb_h = 2150.0
    tx0 = x_max - 220.0 - tb_w
    ty0 = y_min + 220.0
    tx1 = x_max - 220.0
    ty1 = ty0 + tb_h
    _add_rect(msp, tx0, ty0, tx1, ty1, "TITLEBLOCK")

    grade = resolve_effective_building_grade(info)
    p_fmt = str(paper_size or 'A3').upper()
    rows_tb = [
        ("CONG TY TNHH THIET KE VA THI CONG XAY DUNG NGUYEN GIA", "TITLE", 170.0),
        (
            (
                f"CONG TRINH: {_cad_text(info.project_name).upper()} ({info.num_stories} TANG + {_cad_text(info.get_sub_column_role_labels()['mode_label']).upper()}, H={info.total_height_m:.2f}M, H_HAM={float(info.get_sub_column_role_labels()['height_m']):.2f}M - {_cad_text(grade)})"
                if (hasattr(info, "get_sub_column_role_labels") and info.get_sub_column_role_labels().get("is_basement"))
                else f"CONG TRINH: {_cad_text(info.project_name).upper()} ({info.num_stories} TANG, H={info.total_height_m:.2f}M, CO MONG={float(getattr(info.soil, 'foundation_neck_height_m', 1.0) or 0.0):.2f}M - {_cad_text(grade)})"
            ),
            "TITLE",
            136.0,
        ),
        (f"DIA DIEM: {info.location} | CHU DAU TU: {info.client_name or '-'}", "TEXT", 122.0),
        (f"VAT LIEU: BT {info.materials.concrete_grade} | THEP CHINH {info.materials.main_rebar_grade} | SAN {info.materials.slab_rebar_grade} | DAI {info.materials.stirrup_rebar_grade}", "TEXT", 116.0),
        (f"KY SU TK: {info.engineer_name or '-'} | BAN VE: {sheet_code} ({sheet_title}) | KHO {p_fmt} TL {scale_label} | NGAY: {datetime.now().strftime('%d/%m/%Y')}", "TEXT", 114.0),
    ]
    rh = tb_h / len(rows_tb)
    for idx, (txt, lay, h_txt) in enumerate(rows_tb):
        ry_top = ty1 - idx * rh
        ry_bot = ry_top - rh
        msp.add_line((tx0, ry_bot), (tx1, ry_bot), dxfattribs={"layer": "TITLEBLOCK"})
        _add_label(msp, txt, tx0 + 180.0, 0.5 * (ry_top + ry_bot), height=h_txt, layer=lay, align=TextEntityAlignment.MIDDLE_LEFT)


def _build_story_sheet_dxf_bytes(
    info: ProjectInfo,
    results: ProjectResults,
    story_index: int,
    sheet_code: str,
    paper_size: str = "A3",
) -> bytes:
    """Xuất 1 tờ bản vẽ DXF độc lập cho 1 tầng gồm Mặt bằng Kết cấu + Mặt bằng Thép sàn + Khung tên A3/A2."""
    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.MM
    _setup_layers(doc)
    msp = doc.modelspace()
    slab_lvl = get_story_slab_level_name(info.stories, story_index)
    fr_rx, fr_by = _draw_story_framing_plan_dxf(msp, ox=0.0, oy=0.0, info=info, story_index=story_index)
    sl_rx, sl_by = _draw_slab_rebar_plan_dxf(
        msp,
        ox=fr_rx + 1800.0,
        oy=0.0,
        info=info,
        results=results,
        story_index=story_index,
        title_override=f"MAT BANG COT THEP SAN {slab_lvl.upper()}",
    )
    st_cfg = info.stories[story_index]
    _lc_b = max(0.0, float(getattr(st_cfg, "left_cantilever_m", 0.0) or 0.0)) * 1000.0
    top_y = max(4000.0, info.grid.total_length_m * 1000.0) + max(0.0, float(st_cfg.rear_cantilever_m)) * 1000.0 + 2200.0
    _draw_title_block_dxf(
        msp,
        x_min=-2200.0 - _lc_b,
        y_min=min(fr_by, sl_by) - 2600.0,
        x_max=sl_rx + 1400.0,
        y_max=top_y,
        info=info,
        sheet_code=sheet_code,
        sheet_title=f"KET CAU & THEP SAN {slab_lvl.upper()}",
        paper_size=paper_size,
        scale_label="1:50" if str(paper_size).upper() == "A2" else "1:75",
    )
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue().encode("utf-8")


def _build_basement_sheet_dxf_bytes(
    info: ProjectInfo,
    results: ProjectResults,
    sheet_code: str = "KC-HAM",
    paper_size: str = "A3",
) -> bytes:
    """Xuất tờ bản vẽ DXF chi tiết Mặt cắt Tường chắn đất + Bản đáy chống thấm Bán hầm / Tầng hầm BTCT."""
    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.MM
    _setup_layers(doc)
    msp = doc.modelspace()

    bm_res = next((x for x in (results.aux_results or []) if x.get("kind") == "basement"), None)
    if bm_res is None:
        from core.design.basement_design import design_basement_system

        bm_res = design_basement_system(info).to_dict()

    W_mm = max(3000.0, float(bm_res["plan_W_m"]) * 1000.0)
    ch_mm = max(1800.0, float(bm_res["clear_height_m"]) * 1000.0)
    bur_mm = float(bm_res["buried_depth_m"]) * 1000.0
    tw_mm = float(bm_res["wall_thick_mm"])
    tb_mm = float(bm_res["bottom_slab_mm"])
    zw_mm = float(bm_res["water_table_depth_m"]) * 1000.0

    ox, oy = 2500.0, 2600.0
    # Chuẩn SSOT Đợt 37C: mép ngoài vách & bản đáy trùng biên lưới trục [ox .. ox + W_mm], dày tw_mm ăn vào trong
    x_out0, x_out1 = ox, ox + W_mm
    x_in0, x_in1 = x_out0 + tw_mm, x_out1 - tw_mm
    y_bot_lean = oy - 100.0
    y_bot_slab = oy
    y_flr = oy + tb_mm
    y_top = y_flr + ch_mm
    y_ground = y_flr + bur_mm
    y_water = y_ground - zw_mm

    _add_rect(msp, x_out0 - 100.0, y_bot_lean, x_out1 + 100.0, y_bot_slab, "FOUND")
    _add_rect(msp, x_out0, y_bot_slab, x_out1, y_flr, "BEAM")
    _add_rect(msp, x_out0, y_flr, x_in0, y_top, "BEAM")
    _add_rect(msp, x_in1, y_flr, x_out1, y_top, "BEAM")
    _add_rect(msp, x_out0, y_top, x_out1, y_top + 150.0, "SLAB")

    cov = 45.0
    for vx in (x_out0 + cov, x_in0 - cov, x_in1 + cov, x_out1 - cov):
        msp.add_line((vx, y_bot_slab + cov), (vx, y_top + 100.0), dxfattribs={"layer": "REBAR"})
    msp.add_line((x_out0 + cov, y_bot_slab + cov), (x_out1 - cov, y_bot_slab + cov), dxfattribs={"layer": "REBAR"})
    msp.add_line((x_out0 + cov, y_flr - cov), (x_out1 - cov, y_flr - cov), dxfattribs={"layer": "REBAR"})

    above_mm = max(0.0, ch_mm - bur_mm)
    msp.add_line((x_out0 - 1600.0, y_ground), (x_out0, y_ground), dxfattribs={"layer": "GRID"})
    msp.add_line((x_out1, y_ground), (x_out1 + 1600.0, y_ground), dxfattribs={"layer": "GRID"})
    if above_mm > 50.0:
        _add_level_symbol_dxf(msp, x_in0 + 500.0, y_top, "SAN NAP HAM +-0.000")
        _add_level_symbol_dxf(msp, x_out0 - 1100.0, y_ground, f"MDTN -{above_mm / 1000.0:.2f}M")
        _add_level_symbol_dxf(msp, x_in0 + 500.0, y_flr, f"SAN HAM -{ch_mm / 1000.0:.2f}M")
        _add_level_symbol_dxf(msp, x_in0 + 500.0, y_bot_slab, f"DAY HAM -{(ch_mm + tb_mm) / 1000.0:.2f}M")
    else:
        _add_level_symbol_dxf(msp, x_out0 - 1100.0, y_ground, "MDTN / NAP HAM +-0.000")
        _add_level_symbol_dxf(msp, x_in0 + 500.0, y_flr, f"SAN HAM -{bur_mm / 1000.0:.2f}M")
        _add_level_symbol_dxf(msp, x_in0 + 500.0, y_bot_slab, f"DAY HAM -{(bur_mm + tb_mm) / 1000.0:.2f}M")
    if y_water > y_bot_slab - 600.0:
        msp.add_line((x_out0 - 1400.0, y_water), (x_out0, y_water), dxfattribs={"layer": "STAIR"})
        _add_label(msp, f"MNN -{zw_mm / 1000.0:.2f}M", x_out0 - 750.0, y_water + 130.0, height=105.0, layer="STAIR")

    _add_dim_h(msp, x_in0, x_in1, y_bot_lean - 650.0, y_bot_lean)
    _add_dim_h(msp, x_out0, x_out1, y_bot_lean - 1250.0, y_bot_lean)
    _add_dim_v(msp, y_bot_slab, y_flr, x_out1 + 650.0, x_out1)
    _add_dim_v(msp, y_flr, y_top, x_out1 + 650.0, x_out1)
    _add_dim_v(msp, y_bot_slab, y_top, x_out1 + 1300.0, x_out1)

    _add_bar_callout_dxf(
        msp, x_out0 + cov, y_flr + 0.45 * ch_mm, x_out0 - 950.0, y_flr + 0.55 * ch_mm,
        "1", f"VACH NGOAI: {_cad_text(bm_res['wall_rebar_v_outer'])}",
    )
    _add_bar_callout_dxf(
        msp, x_in1 + cov, y_flr + 0.65 * ch_mm, x_out1 + 1850.0, y_flr + 0.72 * ch_mm,
        "2", f"VACH TRONG: {_cad_text(bm_res['wall_rebar_v_inner'])} / NGANG {_cad_text(bm_res['wall_rebar_h'])}",
    )
    _add_bar_callout_dxf(
        msp, 0.5 * (x_in0 + x_in1), y_bot_slab + cov, x_out1 + 1850.0, y_bot_slab + 250.0,
        "3", f"BAN DAY ({int(tb_mm)}MM): {_cad_text(bm_res['slab_rebar_label'])}",
    )

    _add_label(
        msp,
        _cad_text(f"MAT CAT CHI TIET {bm_res['mode_label'].upper()} - TUONG CHAN DAT & BAN DAY CHONG THAM"),
        0.5 * (x_out0 + x_out1),
        y_top + 850.0,
        height=180.0,
        layer="TITLE",
    )
    _ch_rows_dxf = [x for x in (getattr(results, "neck_column_results", None) or []) if str(x.get("col_id", "")).startswith("CH-")]
    _ch_note_dxf = (
        f" | COT HAM ({len(_ch_rows_dxf)} COT): {_ch_rows_dxf[0]['col_id']} {_ch_rows_dxf[0].get('b_mm', '')}x{_ch_rows_dxf[0].get('h_mm', '')} {_cad_text(_ch_rows_dxf[0].get('rebar_label', ''))}"
        if _ch_rows_dxf
        else ""
    )
    _add_label(
        msp,
        _cad_text(
            f"BT {info.materials.concrete_grade}/W8 | DAY NOI K_dn={bm_res['buoyancy_sf']}/1.15 | "
            f"NUT VACH a_crc={bm_res['wall_crack_a_crc_mm']:.3f}/0.20MM | NUT DAY a_crc={bm_res['slab_crack_a_crc_mm']:.3f}/0.20MM | "
            f"KET LUAN: {bm_res['overall_status']}{_ch_note_dxf}"
        ),
        0.5 * (x_out0 + x_out1),
        y_top + 460.0,
        height=115.0,
        layer="TEXT",
    )

    bx0, by0 = x_out0 - 2200.0, y_bot_lean - 2200.0
    bx1, by1 = x_out1 + 4800.0, y_top + 1600.0
    _add_rect(msp, bx0, by0, bx1, by1, "BORDER")
    _add_rect(msp, bx0 + 180.0, by0 + 180.0, bx1 - 180.0, by1 - 180.0, "BORDER")
    tb_w, tb_h = 3400.0, 950.0
    tx0, ty0 = bx1 - 180.0 - tb_w, by0 + 180.0
    _add_rect(msp, tx0, ty0, bx1 - 180.0, ty0 + tb_h, "BORDER")
    _add_label(msp, _cad_text(f"DU AN: {info.project_name}"), tx0 + 120.0, ty0 + 720.0, height=110.0, layer="TITLE", align=TextEntityAlignment.MIDDLE_LEFT)
    _add_label(msp, _cad_text(f"BAN VE: {sheet_code} - TANG HAM / TUONG CHAN DAT ({paper_size})"), tx0 + 120.0, ty0 + 440.0, height=100.0, layer="TEXT", align=TextEntityAlignment.MIDDLE_LEFT)
    _add_label(msp, _cad_text(f"KS: {info.engineer_name or 'Nguyen Quang Minh'} | TCVN 5574:2018"), tx0 + 120.0, ty0 + 190.0, height=95.0, layer="TEXT", align=TextEntityAlignment.MIDDLE_LEFT)

    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue().encode("utf-8")


def _build_transfer_beam_sheet_dxf_bytes(
    info: ProjectInfo,
    results: ProjectResults,
    sheet_code: str = "KC-DC",
    paper_size: str = "A3",
) -> bytes:
    """Xuất tờ bản vẽ DXF chi tiết nút giao Dầm chuyển – Cột cấy (Đai treo gia cường + Vai bò xiên 45°)."""
    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.MM
    _setup_layers(doc)
    msp = doc.modelspace()

    tb_items = [x for x in (results.aux_results or []) if x.get("kind") == "transfer_beam"]
    if not tb_items:
        from core.design.transfer_beam_design import design_all_transfer_systems

        tb_items = [x.to_dict() for x in design_all_transfer_systems(info)]
    if not tb_items:
        buf = io.StringIO()
        doc.write(buf)
        return buf.getvalue().encode("utf-8")

    tb = tb_items[0]
    L_mm = max(3000.0, float(tb["span_m"]) * 1000.0)
    a_mm = float(tb["pos_m"]) * 1000.0
    bh_mm = max(400.0, float(tb["beam_h_mm"]))
    ch_mm = max(200.0, float(tb["col_h_mm"]))
    hz_mm = float(tb["hanger_zone_width_mm"])

    ox, oy = 2200.0, 2800.0
    # 2 gối cột đỡ dầm chuyển ở 2 đầu nhịp
    _add_rect(msp, ox - 300.0, oy - 1200.0, ox, oy + bh_mm + 900.0, "BEAM")
    _add_rect(msp, ox + L_mm, oy - 1200.0, ox + L_mm + 300.0, oy + bh_mm + 900.0, "BEAM")
    # Thân dầm chuyển
    _add_rect(msp, ox, oy, ox + L_mm, oy + bh_mm, "BEAM")
    # Cột cấy mọc lên từ mặt trên dầm chuyển tại vị trí a_mm
    cx = ox + a_mm
    _add_rect(msp, cx - 0.5 * ch_mm, oy + bh_mm, cx + 0.5 * ch_mm, oy + bh_mm + 1800.0, "BEAM")

    # Thép dọc dầm chuyển (trên & dưới) + thép dọc cột cấy neo sâu xuống đáy dầm chuyển
    cov = 45.0
    msp.add_line((ox - 240.0, oy + cov), (ox + L_mm + 240.0, oy + cov), dxfattribs={"layer": "REBAR"})
    msp.add_line((ox - 240.0, oy + bh_mm - cov), (ox + L_mm + 240.0, oy + bh_mm - cov), dxfattribs={"layer": "REBAR"})
    for dx_c in (-0.5 * ch_mm + 40.0, 0.5 * ch_mm - 40.0):
        msp.add_line((cx + dx_c, oy + cov + 20.0), (cx + dx_c, oy + bh_mm + 1750.0), dxfattribs={"layer": "REBAR"})

    # Vùng đai treo gia cường hai bên chân cột cấy
    sp_vis = max(60.0, float(tb.get("hanger_stirrup_spacing_mm", 75) or 75))
    x_hz0 = max(ox + 60.0, cx - 0.5 * hz_mm)
    x_hz1 = min(ox + L_mm - 60.0, cx + 0.5 * hz_mm)
    cur_x = x_hz0
    while cur_x <= x_hz1 + 1e-3:
        if not (cx - 0.5 * ch_mm + 10.0 < cur_x < cx + 0.5 * ch_mm - 10.0):
            msp.add_line((cur_x, oy + cov), (cur_x, oy + bh_mm - cov), dxfattribs={"layer": "STIRRUP"})
        cur_x += sp_vis

    # Cốt vai bò xiên 45° (nếu có)
    if tb.get("needs_bentup_bars"):
        pts_vai = [
            (cx - 0.5 * ch_mm - bh_mm - 350.0, oy + bh_mm - cov - 25.0),
            (cx - 0.5 * ch_mm - bh_mm, oy + bh_mm - cov - 25.0),
            (cx - 0.5 * ch_mm, oy + cov + 25.0),
            (cx + 0.5 * ch_mm, oy + cov + 25.0),
            (cx + 0.5 * ch_mm + bh_mm, oy + bh_mm - cov - 25.0),
            (cx + 0.5 * ch_mm + bh_mm + 350.0, oy + bh_mm - cov - 25.0),
        ]
        msp.add_lwpolyline(pts_vai, dxfattribs={"layer": "REBAR"})

    # Dim & Callout
    _add_dim_h(msp, ox, cx, oy - 550.0, oy)
    _add_dim_h(msp, cx, ox + L_mm, oy - 550.0, oy)
    _add_dim_h(msp, ox, ox + L_mm, oy - 1100.0, oy)
    _add_dim_v(msp, oy, oy + bh_mm, ox + L_mm + 650.0, ox + L_mm + 300.0)

    _add_bar_callout_dxf(msp, cx + 0.5 * ch_mm, oy + bh_mm + 900.0, cx + 1100.0, oy + bh_mm + 1150.0, "1", f"COT CAY {_cad_text(tb['col_id'])}: {_cad_text(tb['col_rebar_label'])}")
    _add_bar_callout_dxf(msp, x_hz1, oy + 0.5 * bh_mm, ox + L_mm + 1250.0, oy + bh_mm + 200.0, "2", f"DAI TREO: {_cad_text(tb['hanger_stirrup_label'])}")
    _add_bar_callout_dxf(msp, cx, oy + cov + 25.0, ox + L_mm + 1250.0, oy - 250.0, "3", f"VAI BO: {_cad_text(tb['bentup_bar_label'])}")

    _add_label(
        msp,
        _cad_text(f"CHI TIET NUT GIAO DAM CHUYEN {tb['transfer_beam_label']} - COT CAY {tb['col_id']} (P_tt={tb['P_total_des_kN']}KN)"),
        ox + 0.5 * L_mm,
        oy + bh_mm + 2300.0,
        height=170.0,
        layer="TITLE",
    )
    _add_label(
        msp,
        _cad_text(
            f"NEN CUC BO: {tb['sigma_loc_MPa']}/{tb['Rb_loc_allow_MPa']} MPA | "
            f"CAT MEP: {tb['V_edge_des_kN']}/{tb['Q_crush_limit_kN']} KN | KET LUAN: {tb['overall_status']}"
        ),
        ox + 0.5 * L_mm,
        oy + bh_mm + 1980.0,
        height=110.0,
        layer="TEXT",
    )

    # Khung bản vẽ & khung tên A3/A2
    bx0, by0 = ox - 1600.0, oy - 1900.0
    bx1, by1 = ox + L_mm + 4600.0, oy + bh_mm + 2800.0
    _add_rect(msp, bx0, by0, bx1, by1, "BORDER")
    _add_rect(msp, bx0 + 160.0, by0 + 160.0, bx1 - 160.0, by1 - 160.0, "BORDER")
    tb_w, tb_h = 3200.0, 900.0
    tx0, ty0 = bx1 - 160.0 - tb_w, by0 + 160.0
    _add_rect(msp, tx0, ty0, bx1 - 160.0, ty0 + tb_h, "BORDER")
    _add_label(msp, _cad_text(f"DU AN: {info.project_name}"), tx0 + 120.0, ty0 + 680.0, height=110.0, layer="TITLE", align=TextEntityAlignment.MIDDLE_LEFT)
    _add_label(msp, _cad_text(f"BAN VE: {sheet_code} - DAM CHUYEN / COT CAY ({paper_size})"), tx0 + 120.0, ty0 + 420.0, height=100.0, layer="TEXT", align=TextEntityAlignment.MIDDLE_LEFT)
    _add_label(msp, _cad_text(f"KS: {info.engineer_name or 'Nguyen Quang Minh'} | TCVN 5574:2018"), tx0 + 120.0, ty0 + 170.0, height=95.0, layer="TEXT", align=TextEntityAlignment.MIDDLE_LEFT)

    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue().encode("utf-8")
