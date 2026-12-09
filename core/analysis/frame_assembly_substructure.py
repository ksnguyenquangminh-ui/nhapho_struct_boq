"""Lắp dựng phần tử cổ móng, đà kiềng/giằng móng, tầng hầm và tải ngầm/nền tầng trệt."""

from __future__ import annotations

from core.analysis.frame_solver import FrameMember
from core.analysis.load_transfer import _split_stairwell_region, build_bay_subpanels, classify_and_split_panel
from core.loads.dead_live_load import SlabLayer, calc_slab_loads, calc_slab_partition_wall_equiv_load, calc_stairwell_plan_loads, calc_wall_line_load, resolve_finishing_layers_for_preset
from models.project_model import ProjectInfo, WallSegment, get_wall_height_on_story_beam_m, make_beam_full_id, make_column_axis_id, make_column_full_id
from typing import Any, Callable, Dict, List, Set, Tuple
from core.analysis.frame_loads_helper import (FrameBuildConfig, _merge_member_point_loads, _rebalance_non_negative_nodal, _rect_overlap_area, _split_slab_load_to_beam_and_col)


def _assemble_substructure_and_ground_floor(ctx: Dict[str, Any]) -> None:
    """Pha 1: Dựng cổ móng/cột hầm, đà kiềng/giằng móng và phân phối tải ngầm/sàn trệt."""
    info = ctx["info"]
    cfg = ctx["cfg"]
    finishing_layers = ctx["finishing_layers"]
    dir_u = ctx["dir_u"]
    frame_axis_label = ctx["frame_axis_label"]
    spans = ctx["spans"]
    x_coords = ctx["x_coords"]
    axis_labels = ctx["axis_labels"]
    trib_width_m = ctx["trib_width_m"]
    has_neck = ctx["has_neck"]
    neck_h_m = ctx["neck_h_m"]
    conc = ctx["conc"]
    _col_xy_labels = ctx["_col_xy_labels"]
    node_grid = ctx["node_grid"]
    members = ctx["members"]
    beam_meta = ctx["beam_meta"]
    col_meta = ctx["col_meta"]
    col_canon_sec = ctx["col_canon_sec"]
    udl_TT = ctx["udl_TT"]
    udl_HT = ctx["udl_HT"]
    udl_TT_std = ctx["udl_TT_std"]
    udl_HT_std = ctx["udl_HT_std"]
    udl_HT_odd = ctx["udl_HT_odd"]
    udl_HT_even = ctx["udl_HT_even"]
    nodal_TT = ctx["nodal_TT"]
    nodal_HT = ctx["nodal_HT"]
    nodal_TT_std = ctx["nodal_TT_std"]
    nodal_HT_std = ctx["nodal_HT_std"]

    _sub_nodal_for_env = None
    if info.stories:
        from models.project_model import get_effective_tie_beam_dims
        from ui.components.p2_ground_loads import (
            _default_t1_wall_height_m,
            _nearest_grid_axis_id,
            compute_substructure_nodal_loads,
            get_ground_slab_bay_load_cfg,
            get_or_sync_ground_wall_configs,
            resolve_substructure_for_project,
        )
        from ui.components.p1_ground_slab import get_or_sync_ground_slab

        st0_cfg = info.stories[0]
        soil_lay_fem = getattr(info.soil, "foundation_layout", None) or {}
        has_v2_sub = isinstance(soil_lay_fem.get("substructure_v2"), dict)

        dk_enabled = bool(getattr(info.soil, "tie_beam_enabled", True))
        soil_dk_b, soil_dk_h = get_effective_tie_beam_dims(info)
        dk_b_mm = soil_dk_b if (int(getattr(cfg, "tie_beam_b_mm", 200) or 200) == 200 and soil_dk_b != 200) else int(getattr(cfg, "tie_beam_b_mm", soil_dk_b) or soil_dk_b)
        dk_h_mm = soil_dk_h if (int(getattr(cfg, "tie_beam_h_mm", 350) or 350) == 350 and soil_dk_h != 350) else int(getattr(cfg, "tie_beam_h_mm", soil_dk_h) or soil_dk_h)
        dk_wall_std = max(0.0, float(getattr(info.soil, "tie_beam_wall_load_kN_m", 0.0) or 0.0)) if dk_enabled else 0.0
        dk_sw_std = ((dk_b_mm / 1000.0) * (dk_h_mm / 1000.0) * 25.0 + dk_wall_std) if dk_enabled else 0.0
        dk_sw_des = dk_sw_std * 1.1

        _bm_fa = getattr(info, "basement", None)
        _has_bm_fa = bool(_bm_fa is not None and getattr(_bm_fa, "enabled", False))
        _bm_st_nm = ("Bán hầm" if str(getattr(_bm_fa, "mode", "ban_ham") or "ban_ham") == "ban_ham" else "Tầng hầm") if _has_bm_fa else "Cổ móng"

        # 0a. Dựng đợt Cột tầng hầm (CH-..., cao H_hầm) HOẶC đốt Cổ móng (CM-..., cao H_cổ)
        if has_neck:
            for c_idx in range(len(x_coords)):
                n_m = node_grid[(-1, c_idx)]
                n_g = node_grid[(0, c_idx)]
                xl, yl = _col_xy_labels(c_idx)
                col_axis_lbl = make_column_axis_id(xl, yl)
                if hasattr(info, "is_column_active") and not info.is_column_active(col_axis_lbl, story_index=(-1 if _has_bm_fa else 0)):
                    continue
                cm_id = f"CH-{col_axis_lbl}" if _has_bm_fa else f"CM-{col_axis_lbl}"
                col_meta[cm_id] = col_axis_lbl

                if _has_bm_fa:
                    cb_c, ch_c = info.get_oriented_basement_column_section_mm(col_axis_lbl)
                elif cfg.use_story_sections and st0_cfg.column_sections and col_axis_lbl in st0_cfg.column_sections:
                    cb_c, ch_c = info.get_oriented_column_section_mm(st0_cfg, col_axis_lbl)
                else:
                    cb_c, ch_c = int(cfg.col_b_mm), int(cfg.col_h_mm)
                col_canon_sec[cm_id] = (cb_c, ch_c)

                fem_cm_b = cb_c if dir_u == "X" else ch_c
                fem_cm_h = ch_c if dir_u == "X" else cb_c
                members.append(
                    FrameMember(
                        id=cm_id,
                        node_i=n_m,
                        node_j=n_g,
                        member_type="column",
                        story_name=_bm_st_nm,
                        b_mm=fem_cm_b,
                        h_mm=fem_cm_h,
                        E_MPa=conc.Eb,
                    )
                )
                udl_TT[cm_id] = 0.0
                udl_HT[cm_id] = 0.0
                udl_TT_std[cm_id] = 0.0
                udl_HT_std[cm_id] = 0.0
                udl_HT_odd[cm_id] = 0.0
                udl_HT_even[cm_id] = 0.0

        # 0b. Dựng hệ Đà kiềng (và Giằng móng đồng cốt khi H_cổ = 0) + tải Phần ngầm / T1
        if has_v2_sub:
            _res_sub = resolve_substructure_for_project(info)
            _sub_nodal = compute_substructure_nodal_loads(info, finishing_layers=finishing_layers, gamma_n=1.0)
            _sub_nodal_for_env = _sub_nodal
            _gw_cfgs = get_or_sync_ground_wall_configs(info) if cfg.use_wall_layout else {}

            # Gom tất cả dầm ở cốt ±0.00: gồm Đà kiềng + (Giằng móng nếu H_cổ = 0, đã tự khử trùng)
            _datum_by_edge: Dict[Tuple[str, str], Tuple[str, Any]] = {}
            for _pb in _res_sub.active_plinth_beams:
                _ax1 = _nearest_grid_axis_id(info, _pb.x1_m, _pb.y1_m)
                _ax2 = _nearest_grid_axis_id(info, _pb.x2_m, _pb.y2_m)
                _datum_by_edge[tuple(sorted((_ax1, _ax2)))] = ("DK", _pb)
            if _res_sub.same_elevation:
                for _tb in _res_sub.active_tie_beams:
                    _ax1 = _nearest_grid_axis_id(info, _tb.x1_m, _tb.y1_m)
                    _ax2 = _nearest_grid_axis_id(info, _tb.x2_m, _tb.y2_m)
                    _datum_by_edge[tuple(sorted((_ax1, _ax2)))] = ("GM", _tb)

            # Tải Sàn Tầng 1 chịu lực (nếu bật) phân bổ 50/50 theo 2 cặp cạnh X-Y
            _gslab_edge_loads: Dict[Tuple[str, str], List[float]] = {}
            if _sub_nodal["slab1_structural"]:
                from core.loads.dead_live_load import (
                    calc_slab_loads as _calc_slab_loads_g,
                    get_default_finishing_layers as _get_default_fl_g,
                    resolve_finishing_layers_for_preset as _resolve_fl_g,
                )
                _ly_g = finishing_layers if finishing_layers is not None else _get_default_fl_g()
                _gcfg = get_or_sync_ground_slab(info)
                _bm_g = _gcfg.get("bay_modes") or {}
                _bh_g = _gcfg.get("bay_thickness_mm") or {}
                for _ix, _lx in enumerate(info.grid.x_spans_m):
                    for _iy, _ly in enumerate(info.grid.y_spans_m):
                        _bk = f"{_ix}-{_iy}"
                        if str(_bm_g.get(_bk, "Sàn chính")) == "Trống":
                            continue
                        _hs_mm = int(_bh_g.get(_bk, _gcfg.get("default_h_mm", 100)) or 100)
                        _bl_c = get_ground_slab_bay_load_cfg(info, _bk)
                        _p_ly = _resolve_fl_g(_bl_c["finishing_preset"], info.finishing_presets, _ly_g)
                        _eff_u = _bl_c["usage_code"] if _bl_c["usage_code"] else st0_cfg.usage
                        _qk_ov = _bl_c["qk_override_kN_m2"] if _bl_c["qk_override_kN_m2"] >= 0 else None
                        _sl1 = _calc_slab_loads_g(_hs_mm, _eff_u, _p_ly, _bl_c["partition_equiv_kN_m2"], _bl_c["extra_dead_kN_m2"], _qk_ov)
                        _area = float(_lx) * float(_ly)
                        _c00 = make_column_axis_id(info.grid.x_labels[_ix], info.grid.y_labels[_iy])
                        _c10 = make_column_axis_id(info.grid.x_labels[_ix + 1], info.grid.y_labels[_iy])
                        _c01 = make_column_axis_id(info.grid.x_labels[_ix], info.grid.y_labels[_iy + 1])
                        _c11 = make_column_axis_id(info.grid.x_labels[_ix + 1], info.grid.y_labels[_iy + 1])
                        for _ea, _eb, _elen in (
                            (_c00, _c10, float(_lx)),
                            (_c01, _c11, float(_lx)),
                            (_c00, _c01, float(_ly)),
                            (_c10, _c11, float(_ly)),
                        ):
                            _ek = tuple(sorted((_ea, _eb)))
                            _acc = _gslab_edge_loads.setdefault(_ek, [0.0, 0.0, 0.0, 0.0])
                            if _elen > 1e-6:
                                _acc[0] += 0.25 * float(_sl1["total_gk"]) * _area / _elen
                                _acc[1] += 0.25 * float(_sl1["total_gd"]) * _area / _elen
                                _acc[2] += 0.25 * float(_sl1["qk"]) * _area / _elen
                                _acc[3] += 0.25 * float(_sl1["qd"]) * _area / _elen

            _inplane_dead_std: Dict[str, float] = {}
            _inplane_dead_des: Dict[str, float] = {}
            _inplane_live_std: Dict[str, float] = {}
            _inplane_live_des: Dict[str, float] = {}

            _act_cidxs_dk = [
                ci for ci in range(len(x_coords))
                if (not hasattr(info, "is_column_active") or info.is_column_active(make_column_axis_id(*_col_xy_labels(ci))))
            ]
            for _dk_i in range(len(_act_cidxs_dk) - 1):
                _ci_l, _ci_r = _act_cidxs_dk[_dk_i], _act_cidxs_dk[_dk_i + 1]
                _xl_l, _yl_l = _col_xy_labels(_ci_l)
                _xl_r, _yl_r = _col_xy_labels(_ci_r)
                _ax_l = make_column_axis_id(_xl_l, _yl_l)
                _ax_r = make_column_axis_id(_xl_r, _yl_r)
                _edge_k = tuple(sorted((_ax_l, _ax_r)))
                _hit = _datum_by_edge.get(_edge_k)
                if _hit is None:
                    continue
                _kind_tag, _seg_obj = _hit

                n_l = node_grid[(0, _ci_l)]
                n_r = node_grid[(0, _ci_r)]
                b_idx = _dk_i
                dk_base = f"{_kind_tag}-{frame_axis_label}({axis_labels[_ci_l]}-{axis_labels[_ci_r]})"
                dk_id = dk_base
                _seg_b = int(_seg_obj.b_mm)
                _seg_h = int(_seg_obj.h_mm)
                _seg_len = abs(float(x_coords[_ci_r]) - float(x_coords[_ci_l]))

                _seg_sw_std = (_seg_b / 1000.0) * (_seg_h / 1000.0) * 25.0
                _seg_sw_des = _seg_sw_std * 1.1

                _w_std_m, _w_des_m = 0.0, 0.0
                if cfg.use_wall_layout and _sub_nodal["has_v2_walls"]:
                    _seg_raw_id = getattr(_seg_obj, "segment_id", None) or getattr(_seg_obj, "pair_id", "")
                    _wc = _gw_cfgs.get(f"{_kind_tag}:{_seg_raw_id}", {})
                    _th_w = int(_wc.get("thickness_mm", 0) or 0)
                    if _th_w > 0:
                        _seg_meta = {
                            "axis_dir": str(_seg_obj.axis_dir).upper(),
                            "axis_line": str(_seg_obj.axis_line),
                        }
                        _ch_w = float(_wc.get("custom_height_m", 0.0) or 0.0)
                        _eff_hw = _ch_w if _ch_w > 0.05 else _default_t1_wall_height_m(info, _seg_meta)
                        _wl1 = calc_wall_line_load(
                            _eff_hw,
                            _th_w,
                            brick_type=str(_wc.get("brick_type", "tuong_gach_ong_xay_vua")),
                            opening_ratio=float(_wc.get("opening_ratio", 0.0) or 0.0),
                        )
                        _w_std_m = float(_wl1["gk_kN_m"])
                        _w_des_m = float(_wl1["gd_kN_m"])
                elif dk_wall_std > 1e-6:
                    _w_std_m = dk_wall_std
                    _w_des_m = dk_wall_std * 1.1

                _s1_g_std, _s1_g_des, _s1_q_std, _s1_q_des = _gslab_edge_loads.get(_edge_k, [0.0, 0.0, 0.0, 0.0])
                _q_tt_std = _seg_sw_std + _w_std_m + _s1_g_std
                _q_tt_des = _seg_sw_des + _w_des_m + _s1_g_des

                members.append(
                    FrameMember(
                        id=dk_id,
                        node_i=n_l,
                        node_j=n_r,
                        member_type="beam",
                        story_name="Cổ móng",
                        b_mm=_seg_b,
                        h_mm=_seg_h,
                        E_MPa=conc.Eb,
                    )
                )
                beam_meta[dk_id] = {
                    "beam_type": "Giằng móng" if _kind_tag == "GM" else "Đà kiềng",
                    "axis_label": f"Trục {frame_axis_label}",
                    "base_label": dk_base,
                    "active": True,
                }
                udl_TT[dk_id] = _q_tt_des
                udl_HT[dk_id] = _s1_q_des
                udl_TT_std[dk_id] = _q_tt_std
                udl_HT_std[dk_id] = _s1_q_std
                udl_HT_odd[dk_id] = _s1_q_des if (b_idx % 2 == 0) else 0.0
                udl_HT_even[dk_id] = _s1_q_des if (b_idx % 2 == 1) else 0.0

                for _ax_end in (_ax_l, _ax_r):
                    _inplane_dead_std[_ax_end] = _inplane_dead_std.get(_ax_end, 0.0) + 0.5 * _q_tt_std * _seg_len
                    _inplane_dead_des[_ax_end] = _inplane_dead_des.get(_ax_end, 0.0) + 0.5 * _q_tt_des * _seg_len
                    _inplane_live_std[_ax_end] = _inplane_live_std.get(_ax_end, 0.0) + 0.5 * _s1_q_std * _seg_len
                    _inplane_live_des[_ax_end] = _inplane_live_des.get(_ax_end, 0.0) + 0.5 * _s1_q_des * _seg_len

            # Bù chính xác phần Cổ móng + Giằng móng + ĐK/Tường T1/Sàn T1 phương vuông góc vào nút n_g
            for c_idx in range(len(x_coords)):
                n_g = node_grid[(0, c_idx)]
                xl, yl = _col_xy_labels(c_idx)
                col_axis_lbl = make_column_axis_id(xl, yl)

                _tot_d_std = (
                    float(_sub_nodal["neck_sw_std"].get(col_axis_lbl, 0.0))
                    + (float(_sub_nodal["t1_wall_std"].get(col_axis_lbl, 0.0)) if cfg.use_wall_layout else 0.0)
                    + float(_sub_nodal["slab1_dead_std"].get(col_axis_lbl, 0.0))
                )
                _tot_d_des = (
                    float(_sub_nodal["neck_sw_des"].get(col_axis_lbl, 0.0))
                    + (float(_sub_nodal["t1_wall_des"].get(col_axis_lbl, 0.0)) if cfg.use_wall_layout else 0.0)
                    + float(_sub_nodal["slab1_dead_des"].get(col_axis_lbl, 0.0))
                )
                _tot_l_std = float(_sub_nodal["slab1_live_std"].get(col_axis_lbl, 0.0))
                _tot_l_des = float(_sub_nodal["slab1_live_des"].get(col_axis_lbl, 0.0))

                _rem_d_std = max(0.0, _tot_d_std - _inplane_dead_std.get(col_axis_lbl, 0.0))
                _rem_d_des = max(0.0, _tot_d_des - _inplane_dead_des.get(col_axis_lbl, 0.0))
                _rem_l_std = max(0.0, _tot_l_std - _inplane_live_std.get(col_axis_lbl, 0.0))
                _rem_l_des = max(0.0, _tot_l_des - _inplane_live_des.get(col_axis_lbl, 0.0))

                fx, fy, mz = nodal_TT[n_g]
                nodal_TT[n_g] = (fx, fy - _rem_d_des, mz)
                fxs, fys, mzs = nodal_TT_std[n_g]
                nodal_TT_std[n_g] = (fxs, fys - _rem_d_std, mzs)
                if _rem_l_des > 1e-9 or _rem_l_std > 1e-9:
                    fhx, fhy, mhz = nodal_HT[n_g]
                    nodal_HT[n_g] = (fhx, fhy - _rem_l_des, mhz)
                    fhxs, fhys, mhzs = nodal_HT_std[n_g]
                    nodal_HT_std[n_g] = (fhxs, fhys - _rem_l_std, mhzs)
        elif has_neck:
            # Nhánh tương thích ngược khi dự án cũ chưa khởi tạo substructure_v2
            for c_idx in range(len(x_coords)):
                n_g = node_grid[(0, c_idx)]
                xl, yl = _col_xy_labels(c_idx)
                col_axis_lbl = make_column_axis_id(xl, yl)
                if hasattr(info, "is_column_active") and not info.is_column_active(col_axis_lbl):
                    continue
                cb_c, ch_c = col_canon_sec[f"CH-{col_axis_lbl}" if _has_bm_fa else f"CM-{col_axis_lbl}"]
                cm_self_std = (cb_c / 1000.0) * (ch_c / 1000.0) * 25.0 * neck_h_m
                perp_dk_std = dk_sw_std * trib_width_m
                node_nk_std = cm_self_std + perp_dk_std
                node_nk_des = node_nk_std * 1.1

                fx, fy, mz = nodal_TT[n_g]
                nodal_TT[n_g] = (fx, fy - node_nk_des, mz)
                fxs, fys, mzs = nodal_TT_std[n_g]
                nodal_TT_std[n_g] = (fxs, fys - node_nk_std, mzs)

            for b_idx in (range(len(spans)) if dk_enabled else []):
                n_l = node_grid[(0, b_idx)]
                n_r = node_grid[(0, b_idx + 1)]
                dk_base = f"DK-{frame_axis_label}({axis_labels[b_idx]}-{axis_labels[b_idx + 1]})"
                dk_id = dk_base
                members.append(
                    FrameMember(
                        id=dk_id,
                        node_i=n_l,
                        node_j=n_r,
                        member_type="beam",
                        story_name="Cổ móng",
                        b_mm=dk_b_mm,
                        h_mm=dk_h_mm,
                        E_MPa=conc.Eb,
                    )
                )
                beam_meta[dk_id] = {
                    "beam_type": "Đà kiềng",
                    "axis_label": f"Trục {frame_axis_label}",
                    "base_label": dk_base,
                    "active": True,
                }
                udl_TT[dk_id] = dk_sw_des
                udl_HT[dk_id] = 0.0
                udl_TT_std[dk_id] = dk_sw_std
                udl_HT_std[dk_id] = 0.0
                udl_HT_odd[dk_id] = 0.0
                udl_HT_even[dk_id] = 0.0

    _export_keys = ("_sub_nodal_for_env",)
    ctx.update({k: v for k, v in locals().items() if k in _export_keys})
