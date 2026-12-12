"""Các hàm lõi đồng bộ chữ ký, tự sinh ô sàn, tính cột 2 phương, Cổ móng và Đà kiềng cho Bước 4."""

from models.project_model import get_story_slab_level_name
"""Trang 4: Thiết kế, bố trí cốt thép & thuyết minh đồng bộ toàn công trình (Sàn, Dầm, Cột 2 phương, Móng, Thang)."""

import hashlib
import inspect
import json
from dataclasses import asdict
from typing import Any, Dict, List, Tuple

import streamlit as st

from config.load_standards import IMPORTANCE_FACTORS
from core.analysis.load_transfer import build_bay_subpanels
from core.design.beam_design import design_beam
from core.design.advanced_tcvn_checks import check_column_biaxial_tcvn5574
from core.design.column_design import design_column, design_column_biaxial
from core.design.slab_design import design_slab_panel
from core.loads.dead_live_load import resolve_finishing_layers_for_preset
from models.geometry_model import SlabPanel
from models.project_model import (
    ProjectInfo,
    make_beam_full_id,
    make_column_axis_id,
    make_column_full_id,
    make_slab_panel_id,
)

_fragment = getattr(st, "fragment", lambda fn: fn)
_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}
_SLAB_DESIGN_PARAMS = set(inspect.signature(design_slab_panel).parameters.keys())


def _compute_sync_sig(info: ProjectInfo, layers: List[Any]) -> str:
    """Tạo chữ ký MD5 cho mô hình Tab 1 + cấu hình tải trọng Tab 2 để phát hiện kết quả cũ (stale)."""
    info_dict = info.to_dict()
    if isinstance(info_dict.get("soil"), dict):
        info_dict["soil"] = {
            k: v
            for k, v in info_dict["soil"].items()
            if k not in ("tie_beam_rebar_count", "tie_beam_rebar_diam_mm")
        }
    layer_payload = [asdict(l) if hasattr(l, "__dataclass_fields__") else str(l) for l in (layers or [])]
    payload = json.dumps(
        {"project": info_dict, "layers": layer_payload},
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    return hashlib.md5(payload.encode("utf-8")).hexdigest()


def _check_step3_sync_warnings(info: ProjectInfo, full_res: Any) -> List[str]:
    """Kiểm tra xem kết quả FEM Bước 3 có đang khớp 1-1 tiết diện & số cấu kiện với Tab 1 hiện tại hay không."""
    if full_res is None:
        return []
    warns: List[str] = []

    expected_beams: Dict[str, Tuple[int, int]] = {}
    for s_idx, story in enumerate(info.stories):
        for bm in story.beams:
            if bm.active:
                expected_beams[make_beam_full_id(bm.label, s_idx)] = (int(bm.b_mm), int(bm.h_mm))
    actual_beams = {b.member_id: (int(b.b_mm), int(b.h_mm)) for b in full_res.all_beam_envelopes}
    if expected_beams != actual_beams:
        warns.append(
            f"Hệ dầm Tab 1 ({len(expected_beams)} dầm) khác với kết quả FEM Bước 3 ({len(actual_beams)} dầm hoặc đã đổi tiết diện b×h)."
        )

    expected_cols: Dict[str, Tuple[int, int]] = {}
    for s_idx, story in enumerate(info.stories):
        for xl in info.grid.x_labels:
            for yl in info.grid.y_labels:
                ax = make_column_axis_id(xl, yl)
                if hasattr(info, "is_column_active") and not info.is_column_active(ax, story_index=s_idx):
                    continue
                expected_cols[make_column_full_id(xl, yl, s_idx)] = info.get_oriented_column_section_mm(story, ax, story_index=s_idx)
    actual_cols = {c.member_id: (int(c.b_mm), int(c.h_mm)) for c in full_res.all_column_envelopes}
    if expected_cols != actual_cols:
        warns.append(
            f"Tiết diện/số lượng cột Tab 1 ({len(expected_cols)} đoạn) khác với kết quả FEM Bước 3 ({len(actual_cols)} đoạn)."
        )
    return warns


def _autogenerate_slabs_with_keys(info: ProjectInfo) -> Tuple[List[SlabPanel], Dict[Tuple[str, str], Tuple[int, str, float]]]:
    """
    Sinh danh sách ô sàn & ban công đồng bộ 100% với Tab 1 & Tab 2:
    - Tự bỏ qua ô Trống và ô Cầu thang chiếm trọn ô (cầu thang tính riêng ở mục Cầu thang bộ).
    - Tự áp dụng công năng riêng (SlabLoadConfig.usage_code) và chiều dày riêng từng ô/ban công.
    - Trả kèm bảng ánh xạ (story_name, panel_id) -> (story_index, bay_key, eff_area_m2).
    """
    slabs: List[SlabPanel] = []
    key_map: Dict[Tuple[str, str], Tuple[int, str, float]] = {}
    nx, ny = len(info.grid.x_spans_m), len(info.grid.y_spans_m)
    pre_hs = int(info.preliminary.slab_h_mm)

    for s_idx, story in enumerate(info.stories):
        slab_lvl_name = get_story_slab_level_name(info.stories, s_idx)
        main_cnt = 0
        roof_cnt = 0
        for ix, lx in enumerate(info.grid.x_spans_m):
            for iy, ly in enumerate(info.grid.y_spans_m):
                mode = info.get_bay_mode(story, ix, iy)
                sw_geom = info.analyze_bay_stairwell_geometry(s_idx, ix, iy)
                _gt_op_a = sum(
                    max(0.0, float(op.get("width_m", 0.0) or 0.0)) * max(0.0, float(op.get("length_m", 0.0) or 0.0))
                    for op in (getattr(story, "slab_openings", None) or [])
                    if isinstance(op, dict) and str(op.get("bay_key", "")) == f"{ix}-{iy}"
                )
                rem_area = max(0.0, float(sw_geom["net_area_m2"]) - _gt_op_a)
                if sw_geom["is_full_opening"] or rem_area <= 1e-6:
                    continue

                if mode == "Sân thượng":
                    roof_cnt += 1
                    base_panel_id = make_slab_panel_id(mode, roof_cnt)
                else:
                    main_cnt += 1
                    base_panel_id = make_slab_panel_id(mode, main_cnt)

                is_x_edge = (ix == 0) or (ix == nx - 1)
                is_y_edge = (iy == 0) or (iy == ny - 1)
                if nx == 1 and ny == 1:
                    edge = "4_ngam"
                elif is_x_edge and is_y_edge:
                    edge = "2_ngam_ke"
                elif is_x_edge or is_y_edge:
                    edge = "3_ngam_1_khop"
                else:
                    edge = "4_ngam"

                # Đồng bộ điều kiện biên thực tế theo số cạnh dầm đỡ hợp lệ (tự chuyển Sàn công-xôn khi chỉ có 1 cạnh đỡ)
                from core.geometry.topology_validator import validate_story_topology as _val_st_topo

                _sr_topo = _val_st_topo(info, s_idx)
                _sl_topo = _sr_topo.slab_roles.get(f"{ix}-{iy}")
                if _sl_topo is not None and _sl_topo.edge_condition_override:
                    edge = _sl_topo.edge_condition_override

                # Khi ô sàn có lỗ mở cầu thang bán phần: hạ 1 bậc liên kết biên (do có cạnh tự do mép lỗ)
                if sw_geom["sw_rect"] is not None:
                    if edge == "4_ngam":
                        edge = "3_ngam_1_khop"
                    elif edge == "3_ngam_1_khop":
                        edge = "2_ngam_ke"

                bay_key = f"{ix}-{iy}"
                bay_cfg = info.get_bay_load_config(story, bay_key)
                eff_usage = bay_cfg.usage_code if bay_cfg.usage_code else ("I1_SAN_THUONG" if mode == "Sân thượng" else story.usage)
                subpanels = build_bay_subpanels(info, story, ix, iy)
                if len(subpanels) <= 1:
                    des_lx = round(float(sw_geom["design_lx_m"]), 2)
                    des_ly = round(float(sw_geom["design_ly_m"]), 2)
                    slabs.append(
                        SlabPanel(
                            id=base_panel_id,
                            story_name=slab_lvl_name,
                            lx_m=des_lx,
                            ly_m=des_ly,
                            thickness_mm=info.get_bay_thickness_mm(story, ix, iy),
                            usage=eff_usage,
                            edge_condition=edge,
                        )
                    )
                    key_map[(slab_lvl_name, base_panel_id)] = (s_idx, bay_key, rem_area)
                else:
                    area_scale = rem_area / max(lx * ly, 1e-6)
                    for sp_i, sp in enumerate(subpanels, start=1):
                        sub_id = f"{base_panel_id}-{sp_i}"
                        slabs.append(
                            SlabPanel(
                                id=sub_id,
                                story_name=slab_lvl_name,
                                lx_m=round(float(sp["lx_m"]), 2),
                                ly_m=round(float(sp["ly_m"]), 2),
                                thickness_mm=info.get_bay_thickness_mm(story, ix, iy),
                                usage=eff_usage,
                                edge_condition=edge,
                            )
                        )
                        key_map[(slab_lvl_name, sub_id)] = (s_idx, bay_key, max(float(sp["area_m2"]) * area_scale, 1e-6))

        if story.front_cantilever_m > 0:
            fc_h = int(getattr(story, "front_cantilever_h_mm", pre_hs))
            bc_cfg = info.get_bay_load_config(story, "BC-FRONT")
            bc_usage = bc_cfg.usage_code if bc_cfg.usage_code else "A1_BAN_CONG"
            fc_len = round(float(story.front_cantilever_m), 2)
            slabs.append(
                SlabPanel(
                    id="BC-Truoc",
                    story_name=slab_lvl_name,
                    lx_m=fc_len,
                    ly_m=info.grid.total_width_m,
                    thickness_mm=fc_h,
                    usage=bc_usage,
                    edge_condition="cong_xon",
                )
            )
            key_map[(slab_lvl_name, "BC-Truoc")] = (s_idx, "BC-FRONT", max(fc_len * info.grid.total_width_m, 1e-6))

        if story.rear_cantilever_m > 0:
            rc_h = int(getattr(story, "rear_cantilever_h_mm", pre_hs))
            bc_cfg = info.get_bay_load_config(story, "BC-REAR")
            bc_usage = bc_cfg.usage_code if bc_cfg.usage_code else "A1_BAN_CONG"
            rc_len = round(float(story.rear_cantilever_m), 2)
            slabs.append(
                SlabPanel(
                    id="BC-Sau",
                    story_name=slab_lvl_name,
                    lx_m=rc_len,
                    ly_m=info.grid.total_width_m,
                    thickness_mm=rc_h,
                    usage=bc_usage,
                    edge_condition="cong_xon",
                )
            )
            key_map[(slab_lvl_name, "BC-Sau")] = (s_idx, "BC-REAR", max(rc_len * info.grid.total_width_m, 1e-6))

        for _side_attr, _h_attr, _bc_key, _bc_id in (
            ("left_cantilever_m", "left_cantilever_h_mm", "BC-LEFT", "BC-Trai"),
            ("right_cantilever_m", "right_cantilever_h_mm", "BC-RIGHT", "BC-Phai"),
        ):
            _sc_len = round(float(getattr(story, _side_attr, 0.0) or 0.0), 2)
            if _sc_len > 0.01:
                _sc_h = int(getattr(story, _h_attr, pre_hs) or pre_hs)
                _bc_cfg = info.get_bay_load_config(story, _bc_key)
                _bc_u = _bc_cfg.usage_code if _bc_cfg.usage_code else "A1_BAN_CONG"
                slabs.append(
                    SlabPanel(
                        id=_bc_id,
                        story_name=slab_lvl_name,
                        lx_m=_sc_len,
                        ly_m=info.grid.total_length_m,
                        thickness_mm=_sc_h,
                        usage=_bc_u,
                        edge_condition="cong_xon",
                    )
                )
                key_map[(slab_lvl_name, _bc_id)] = (s_idx, _bc_key, max(_sc_len * info.grid.total_length_m, 1e-6))

    return slabs, key_map


def _autogenerate_slabs_from_grid(info: ProjectInfo) -> List[SlabPanel]:
    """Tự động sinh danh sách ô sàn & ban công đồng bộ 100% từ Tab 1 & Tab 2."""
    slabs, _ = _autogenerate_slabs_with_keys(info)
    return slabs


def _calc_beam_balcony_torsion_kNm(info: ProjectInfo, b_env: Any, layers: List[Any], railing_line_load_kN_m: float | None = None) -> Tuple[float, str]:
    """Tính mô-men xoắn T_max (kNm) tác dụng lên dầm biên trục trước/sau đỡ ban công công-xôn."""
    from core.loads.dead_live_load import calc_slab_loads

    ax_lbl = str(getattr(b_env, "axis_label", "") or "")
    y_first = f"Trục {info.grid.y_labels[0]}" if info.grid.y_labels else ""
    y_last = f"Trục {info.grid.y_labels[-1]}" if info.grid.y_labels else ""
    x_first = f"Trục {info.grid.x_labels[0]}" if info.grid.x_labels else ""
    x_last = f"Trục {info.grid.x_labels[-1]}" if info.grid.x_labels else ""
    if ax_lbl not in (y_first, y_last, x_first, x_last):
        return 0.0, ""

    story = next((st_c for st_c in info.stories if st_c.name == b_env.story_name), None)
    if story is None:
        return 0.0, ""

    is_x_side = ax_lbl in (x_first, x_last)
    if not is_x_side:
        is_front = ax_lbl == y_first
        bc_len = float(story.front_cantilever_m if is_front else story.rear_cantilever_m)
        bc_key = "BC-FRONT" if is_front else "BC-REAR"
        bc_h = int(getattr(story, "front_cantilever_h_mm" if is_front else "rear_cantilever_h_mm", info.preliminary.slab_h_mm))
        side_vi = "trước" if is_front else "sau"
    else:
        is_left = ax_lbl == x_first
        bc_len = float(getattr(story, "left_cantilever_m" if is_left else "right_cantilever_m", 0.0) or 0.0)
        bc_key = "BC-LEFT" if is_left else "BC-RIGHT"
        bc_h = int(getattr(story, "left_cantilever_h_mm" if is_left else "right_cantilever_h_mm", info.preliminary.slab_h_mm) or info.preliminary.slab_h_mm)
        side_vi = "hông trái" if is_left else "hông phải"
    if bc_len <= 0.05:
        return 0.0, ""
    bc_cfg = info.get_bay_load_config(story, bc_key)
    bc_fin = resolve_finishing_layers_for_preset(bc_cfg.finishing_preset, info.finishing_presets, layers)
    bc_usage = bc_cfg.usage_code if bc_cfg.usage_code else "A1_BAN_CONG"
    qk_ov = bc_cfg.qk_override_kN_m2 if bc_cfg.qk_override_kN_m2 >= 0.0 else None
    sl_bc = calc_slab_loads(
        bc_h,
        bc_usage,
        bc_fin,
        partition_load_kN_m2=bc_cfg.partition_equiv_kN_m2,
        extra_dead_kN_m2=bc_cfg.extra_dead_kN_m2,
        qk_override_kN_m2=qk_ov,
    )
    gamma_n = float(IMPORTANCE_FACTORS.get(info.importance_class, 1.0))
    rail_k = 0.0 if railing_line_load_kN_m is None else max(0.0, float(railing_line_load_kN_m))
    rail_d = max(0.0, rail_k) * 1.1
    m_cant_m = (sl_bc["total_design_kN_m2"] * (bc_len ** 2) / 2.0 + rail_d * bc_len) * gamma_n

    # Kiểm tra ô kề phía trong có bản sàn liên tục cân bằng hay để Trống (thông tầng)
    if not is_x_side:
        adj_iy = 0 if ax_lbl == y_first else max(0, len(info.grid.y_spans_m) - 1)
        has_inner_slab = any(info.get_bay_mode(story, ix, adj_iy) != "Trống" for ix in range(len(info.grid.x_spans_m)))
    else:
        adj_ix = 0 if ax_lbl == x_first else max(0, len(info.grid.x_spans_m) - 1)
        has_inner_slab = any(info.get_bay_mode(story, adj_ix, iy) != "Trống" for iy in range(len(info.grid.y_spans_m)))
    k_compat = 0.5 if has_inner_slab else 1.0
    T_max = round(k_compat * m_cant_m * float(b_env.span_m) / 2.0, 2)
    ctx = (
        f"Ban công {side_vi} L={bc_len:.2f}m "
        + ("(xoắn tương thích k=0.5 do sàn trong liên tục)" if has_inner_slab else "(xoắn cân bằng 100%, ô kề trống)")
    )
    return T_max, ctx


def _extract_fnd_biaxial_moments(
    fem_r: Any, n_des_use: float, m_ratio: float
) -> Tuple[float, float, float, float, float]:
    """Trả về (m_eq_des, mx_des, my_des, mx_std, my_std) đồng bộ 2 phương từ gối FEM Bước 3."""
    if fem_r is not None:
        mx_d = abs(float(getattr(fem_r, "Mx_max_kNm", 0.0) or 0.0))
        my_d = abs(float(getattr(fem_r, "My_max_kNm", 0.0) or 0.0))
        if mx_d <= 1e-6 and my_d <= 1e-6:
            mx_d = abs(float(getattr(fem_r, "M_max_kNm", 0.0) or 0.0))
        if mx_d <= 1e-6 and my_d <= 1e-6:
            mx_d = n_des_use * m_ratio
        mx_s = abs(float(getattr(fem_r, "Mx_std_kNm", 0.0) or 0.0)) or (mx_d / 1.15)
        my_s = abs(float(getattr(fem_r, "My_std_kNm", 0.0) or 0.0)) or (my_d / 1.15)
        m_eq = round((mx_d ** 2 + my_d ** 2) ** 0.5 if (mx_d > 0 and my_d > 0) else max(mx_d, my_d), 1)
        return m_eq, round(mx_d, 1), round(my_d, 1), round(mx_s, 1), round(my_s, 1)
    mx_d = round(n_des_use * m_ratio, 1)
    return mx_d, mx_d, 0.0, round(mx_d / 1.15, 1), 0.0


def _format_prelim_fnd_label(info: ProjectInfo, f_id: str) -> str:
    """Định dạng kích thước móng sơ bộ người dùng đã chọn ở Tab 1.6 để đối chiếu trực tiếp tại Tab 4."""
    saved = info.foundation_prelim_dims.get(f_id)
    if not saved or len(saved) < 2:
        return "Chưa chốt Tab 1.6"
    b_val, h_val = int(saved[0]), int(saved[1])
    if info.soil.foundation_type == "Móng cọc ép":
        return f"{b_val} cọc • H={h_val} mm"
    if info.soil.foundation_type == "Móng băng":
        return f"B={b_val} × H={h_val} mm"
    return f"{b_val} × {h_val} mm"


def _design_column_two_directions_uniaxial(
    c_env: Any,
    info: ProjectInfo,
    psi_val: float,
) -> Dict[str, Any]:
    """
    Kiểm tra cốt thép cột độc lập trên CẢ 2 phương uốn (X theo cạnh h, Y theo cạnh b)
    và chọn phương khống chế bất lợi hơn, vẫn giữ nguyên tiết diện chuẩn (b_mm, h_mm) của Tab 1.
    """
    mx = float(getattr(c_env, "Mx_max_kNm", 0.0) or c_env.M_max_kNm)
    my = float(getattr(c_env, "My_max_kNm", 0.0))
    n_corr_x = float(getattr(c_env, "N_corr_Mx_kN", 0.0) or c_env.N_corr_Mmax_kN)
    n_corr_y = float(getattr(c_env, "N_corr_My_kN", 0.0) or c_env.N_max_kN)

    pairs_x = [
        (c_env.N_max_kN, min(c_env.M_corr_Nmax_kNm, mx) if mx > 0 else c_env.M_corr_Nmax_kNm),
        (n_corr_x, mx),
    ]
    res_x = design_column(
        col_id=c_env.member_id,
        story_name=c_env.story_name,
        height_m=c_env.height_m,
        b_mm=c_env.b_mm,
        h_mm=c_env.h_mm,
        pairs_N_M=pairs_x,
        concrete_grade=info.materials.concrete_grade,
        main_rebar_grade=info.materials.main_rebar_grade,
        psi_length_factor=psi_val,
    ).to_dict()

    gov_dir = "Phương X (uốn theo h)"
    chosen = res_x

    if my > 1e-3:
        pairs_y = [
            (c_env.N_max_kN, min(c_env.M_corr_Nmax_kNm, my)),
            (n_corr_y, my),
        ]
        res_y = design_column(
            col_id=c_env.member_id,
            story_name=c_env.story_name,
            height_m=c_env.height_m,
            b_mm=c_env.h_mm,
            h_mm=c_env.b_mm,
            pairs_N_M=pairs_y,
            concrete_grade=info.materials.concrete_grade,
            main_rebar_grade=info.materials.main_rebar_grade,
            psi_length_factor=psi_val,
        ).to_dict()

        y_is_worse = (
            res_y["As_total_req_mm2"] > res_x["As_total_req_mm2"] + 1e-3
            or (res_y["overall_status"] != "ĐẠT" and res_x["overall_status"] == "ĐẠT")
        )
        if y_is_worse:
            chosen = res_y
            chosen["b_mm"] = int(c_env.b_mm)
            chosen["h_mm"] = int(c_env.h_mm)
            gov_dir = "Phương Y (uốn theo b)"

    chosen["axis_label"] = c_env.axis_label
    chosen["governing_dir"] = gov_dir
    chosen["Mx_max_kNm"] = round(mx, 2)
    chosen["My_max_kNm"] = round(my, 2)
    chosen["N_lt_kN"] = round(float(getattr(c_env, "N_lt_kN", 0.0)), 2)
    return chosen


def _design_column_two_directions(c_env: Any, info: ProjectInfo, psi_val: float) -> Dict[str, Any]:
    """Thiết kế cột xét đủ 2 phương phẳng X, Y và kiểm tra nén lệch tâm xiên đồng thời (N, Mx, My)."""
    d_uni = _design_column_two_directions_uniaxial(c_env, info, psi_val)
    n_max = float(getattr(c_env, "N_max_kN", d_uni.get("N_design_kN", 0.0)) or 0.0)
    mx_max = abs(float(getattr(c_env, "Mx_max_kNm", 0.0) or 0.0))
    my_max = abs(float(getattr(c_env, "My_max_kNm", 0.0) or 0.0))

    triplets: List[Tuple[float, float, float]] = []
    px = getattr(c_env, "pairs_N_Mx", None) or getattr(c_env, "pairs_x", None) or []
    py = getattr(c_env, "pairs_N_My", None) or getattr(c_env, "pairs_y", None) or []
    if px and py:
        triplets.append((max(float(px[0][0]), float(py[0][0])), abs(float(px[0][1])), abs(float(py[0][1]))))
        mx_env = max((abs(float(m)) for _, m in px), default=mx_max)
        my_env = max((abs(float(m)) for _, m in py), default=my_max)
        n_at_mx = max(px, key=lambda t: abs(float(t[1])))[0]
        n_at_my = max(py, key=lambda t: abs(float(t[1])))[0]
        triplets.append((float(n_at_mx), mx_env, 0.7 * my_env))
        triplets.append((float(n_at_my), 0.7 * mx_env, my_env))
    elif mx_max > 1e-3 and my_max > 1e-3:
        n_cx = float(getattr(c_env, "N_corr_Mx_kN", 0.0) or n_max)
        n_cy = float(getattr(c_env, "N_corr_My_kN", 0.0) or n_max)
        triplets.extend(
            [
                (n_max, mx_max, 0.7 * my_max),
                (n_max, 0.7 * mx_max, my_max),
                (n_cx, mx_max, 0.7 * my_max),
                (n_cy, 0.7 * mx_max, my_max),
            ]
        )
    n_min_env = float(getattr(c_env, "N_min_kN", 0.0) or 0.0)
    m_c_nmin = abs(float(getattr(c_env, "M_corr_Nmin_kNm", 0.0) or 0.0))
    if n_min_env < n_max - 1e-3 and (mx_max > 1e-3 or my_max > 1e-3 or m_c_nmin > 1e-3):
        mx_at_nmin = min(mx_max, max(m_c_nmin, 0.7 * mx_max)) if mx_max > 1e-3 else 0.0
        my_at_nmin = min(my_max, max(m_c_nmin, 0.7 * my_max)) if my_max > 1e-3 else 0.0
        n_min_use = n_min_env if n_min_env < -1e-3 else max(1.0, n_min_env)
        triplets.append((n_min_use, mx_at_nmin, 0.7 * my_max))
        triplets.append((n_min_use, 0.7 * mx_max, my_at_nmin))

    if triplets and any(mx > 1e-3 and my > 1e-3 for _, mx, my in triplets):
        b_mm = int(d_uni.get("b_mm", 200))
        h_mm = int(d_uni.get("h_mm", 200))
        biax = design_column_biaxial(
            col_id=str(d_uni.get("col_id", "")),
            story_name=str(d_uni.get("story_name", "")),
            height_m=float(d_uni.get("height_m", 3.4)),
            b_mm=b_mm,
            h_mm=h_mm,
            triplets_N_Mx_My=triplets,
            concrete_grade=info.materials.concrete_grade,
            main_rebar_grade=info.materials.main_rebar_grade,
            psi_length_factor=psi_val,
        )
        uni_fail = "KHÔNG ĐẠT" in str(d_uni.get("overall_status", ""))
        biax_fail = "KHÔNG ĐẠT" in biax.overall_status
        if (biax_fail and not uni_fail) or (biax.As_total_req_mm2 > float(d_uni.get("As_total_req_mm2", 0.0)) + 1e-6):
            for k in (
                "N_design_kN", "M_design_kNm", "slenderness_lambda", "eta_factor",
                "eccentricity_case", "As_total_calc_mm2", "As_total_req_mm2",
                "rebar_count", "rebar_diam_mm", "rebar_label", "As_total_prov_mm2",
                "mu_total_pct", "stirrup_label", "overall_status", "note",
            ):
                d_uni[k] = getattr(biax, k)
            d_uni["governing_dir"] = "Xiên 2P (X+Y)"
        d_uni["biaxial_checked"] = True
    d_uni["psi_length_factor"] = psi_val

    # Hậu kiểm Bresler 2 phương đồng bộ 100% với bộ cảnh báo:
    # Nếu tiết diện hiện tại chỉ thiếu thép nhẹ -> tự nâng 1-2 bậc đường kính (giữ μ <= 3.5%) thay vì ép tăng bê tông vô lý.
    if "KHÔNG ĐẠT" not in str(d_uni.get("overall_status", "")):
        from core.design.column_design import get_rebar_area_mm2

        b_chk = int(d_uni.get("b_mm", 200) or 200)
        h_chk = int(d_uni.get("h_mm", 300) or 300)
        chk_rec = dict(d_uni)
        chk_rec.setdefault("Mx_max_kNm", mx_max)
        chk_rec.setdefault("My_max_kNm", my_max)
        bx_now = check_column_biaxial_tcvn5574(chk_rec, info.materials.concrete_grade, info.materials.main_rebar_grade)

        if not bool(bx_now.get("ok", True)):
            valid_counts = [4, 6] if max(b_chk, h_chk) <= 350 else [4, 6, 8]
            diams = [14, 16, 18, 20, 22, 25]
            cur_as = float(d_uni.get("As_total_prov_mm2", 0.0) or 0.0)
            cands = []
            for nb in valid_counts:
                for db in diams:
                    ar = float(get_rebar_area_mm2(db, nb))
                    mu_c = (ar / max(b_chk * h_chk, 1.0)) * 100.0
                    if ar > cur_as + 1e-3 and mu_c <= 3.5 + 1e-6:
                        cands.append((ar, nb, db, mu_c))
            cands.sort(key=lambda x: (x[0], x[1]))

            found_rebar = None
            for ar, nb, db, mu_c in cands:
                trial = dict(chk_rec)
                trial["rebar_count"] = nb
                trial["rebar_diam_mm"] = db
                bx_tr = check_column_biaxial_tcvn5574(trial, info.materials.concrete_grade, info.materials.main_rebar_grade)
                if bool(bx_tr.get("ok", False)):
                    found_rebar = (ar, nb, db, mu_c, bx_tr)
                    break

            if found_rebar is not None:
                ar, nb, db, mu_c, bx_tr = found_rebar
                d_stir = 8 if db >= 18 else 6
                s_mid = min(200, int(15 * db))
                d_uni["rebar_count"] = nb
                d_uni["rebar_diam_mm"] = db
                d_uni["rebar_label"] = f"{nb}Ø{db}"
                d_uni["As_total_prov_mm2"] = round(ar, 1)
                d_uni["mu_total_pct"] = round(mu_c, 2)
                d_uni["stirrup_label"] = f"Ø{d_stir}a100/{s_mid}"
                d_uni["overall_status"] = "ĐẠT"
                extra_n = f"Nâng thép đạt lệch tâm xiên 2P (D/C={bx_tr['dc_bresler']:.2f})"
                d_uni["note"] = f"{d_uni.get('note', '')}; {extra_n}".strip("; ")
            else:
                d_uni["overall_status"] = "KHÔNG ĐẠT"
                extra_n = f"Không đạt nén lệch tâm xiên 2P (D/C={bx_now['dc_bresler']:.2f} > 1.00 ở μ ≤ 3.5%) — cần tăng tiết diện cột"
                d_uni["note"] = f"{d_uni.get('note', '')}; {extra_n}".strip("; ")

    # Kiểm tra hiệu ứng Cột ngắn (Short Column) tại các cột biên ôm dầm chiếu nghỉ ô Cầu thang
    _sc_axes, _sc_stories = _get_stair_short_column_axes(info)
    _ax_cur = str(d_uni.get("axis_label", "") or "")
    _st_cur = str(d_uni.get("story_name", "") or "")
    if _ax_cur in _sc_axes and _st_cur in _sc_stories:
        _h_st_m = max(2.2, float(d_uni.get("height_m", 3.4) or 3.4))
        _h_short_mm = 0.5 * _h_st_m * 1000.0
        _b_sc = int(d_uni.get("b_mm", 200) or 200)
        _h_sc = int(d_uni.get("h_mm", 300) or 300)
        _slend_short = _h_short_mm / max(float(max(_b_sc, _h_sc)), 100.0)
        _v_env = max(
            abs(float(getattr(c_env, "V_max_kN", 0.0) or 0.0)),
            abs(float(getattr(c_env, "Vx_max_kN", 0.0) or 0.0)),
            abs(float(getattr(c_env, "Vy_max_kN", 0.0) or 0.0)),
        )
        # Hệ số khuếch đại lực cắt cột ngắn k_V = 1.50 (do dầm chiếu nghỉ chia đôi nhịp cột làm tăng độ cứng cắt)
        _v_short_des = round(1.50 * _v_env, 2)
        from config.materials import get_concrete as _get_conc_sc, get_rebar as _get_reb_sc
        from config.rebar_catalog import REBAR_CATALOG as _RC_SC
        from core.design.beam_design import _calc_beam_shear_qu_kN as _calc_sc_qu_kN

        _conc_sc = _get_conc_sc(info.materials.concrete_grade)
        _rstir_sc = _get_reb_sc(info.materials.stirrup_rebar_grade)
        _b_sh = min(_b_sc, _h_sc)
        _h_sh = max(_b_sc, _h_sc)
        _h0_sc = max(120.0, float(_h_sh) - 40.0)
        _q_crush_sc = round(0.30 * _conc_sc.Rb * float(_b_sh) * _h0_sc / 1000.0, 1)
        _d_init_sc = 10 if (_v_short_des > 0.65 * _q_crush_sc or int(d_uni.get("rebar_diam_mm", 16) or 16) >= 22) else 8
        _d_stir_sc = _d_init_sc
        _qu_sc = 0.0
        for _d_try in ([10] if _d_init_sc == 10 else [8, 10]):
            _asw_sc = 2.0 * float(_RC_SC[_d_try].area_mm2)
            _qsw_sc = (_rstir_sc.Rsw * _asw_sc) / 100.0
            _qu_try = float(_calc_sc_qu_kN(_b_sh, _h0_sc, _conc_sc.Rbt, _qsw_sc))
            _d_stir_sc = _d_try
            _qu_sc = _qu_try
            if _qu_try >= _v_short_des - 1e-4:
                break
        _q_cap_sc = round(min(_q_crush_sc, _qu_sc), 1)
        d_uni["short_column_stair"] = True
        d_uni["V_short_col_kN"] = _v_short_des
        d_uni["Q_short_col_cap_kN"] = _q_cap_sc
        d_uni["stirrup_label"] = f"Ø{_d_stir_sc}a100 (suốt chiều cao — cột ngắn chiếu nghỉ)"
        if _v_short_des > _q_crush_sc + 1e-4:
            d_uni["overall_status"] = "KHÔNG ĐẠT"
            _sc_note = (
                f"Cột ngắn chiếu nghỉ (H_ngắn/h={_slend_short:.1f}): "
                f"1.5·V={_v_short_des:.1f} > 0.3·Rb·b·h0={_q_crush_sc:.1f} kN — tăng tiết diện cột"
            )
        elif _v_short_des > _qu_sc + 1e-4:
            d_uni["overall_status"] = "KHÔNG ĐẠT"
            _sc_note = (
                f"Cột ngắn chiếu nghỉ (H_ngắn/h={_slend_short:.1f}): "
                f"1.5·V={_v_short_des:.1f} > Qu(Ø{_d_stir_sc}a100)={_qu_sc:.1f} kN — tăng tiết diện cột"
            )
        else:
            _sc_note = (
                f"Cột ngắn chiếu nghỉ cầu thang (H_ngắn/h={_slend_short:.1f}, "
                f"1.5·V={_v_short_des:.1f} ≤ Qu={_q_cap_sc:.1f} kN): đã thắt đai dày Ø{_d_stir_sc}a100 suốt thân cột"
            )
        d_uni["note"] = f"{d_uni.get('note', '')}; {_sc_note}".strip("; ")

    return d_uni


def _get_stair_short_column_axes(info: ProjectInfo) -> Tuple[set, set]:
    """Trả về (tập trục cột biên ôm dầm chiếu nghỉ, tập tên tầng có cầu thang) để kiểm soát cột ngắn."""
    sw = getattr(info, "stairwell", None)
    if sw is None or not bool(getattr(sw, "enabled", False)) or not info.stories:
        return set(), set()
    x_lbls = list(info.grid.x_labels or [])
    y_lbls = list(info.grid.y_labels or [])
    ix = int(getattr(sw, "bay_ix", 0) or 0)
    iy = int(getattr(sw, "bay_iy", 0) or 0)
    if not (0 <= ix < len(x_lbls) - 1 and 0 <= iy < len(y_lbls) - 1):
        return set(), set()
    s0 = max(0, min(int(getattr(sw, "start_story_index", 0) or 0), len(info.stories) - 1))
    s1 = max(s0, min(int(getattr(sw, "end_story_index", len(info.stories) - 1)), len(info.stories) - 1))
    st_names = {info.stories[i].name for i in range(s0, s1 + 1)}
    span_dir = str(getattr(sw, "span_direction", "Y") or "Y").upper()
    full_bay = bool(getattr(sw, "full_bay", True))
    anchor = str(getattr(sw, "anchor", "Trái") or "Trái")
    # Các trục cột biên của ô thang mà dầm chiếu nghỉ gối vào
    c_bl = make_column_axis_id(x_lbls[ix], y_lbls[iy])
    c_br = make_column_axis_id(x_lbls[ix + 1], y_lbls[iy])
    c_tl = make_column_axis_id(x_lbls[ix], y_lbls[iy + 1])
    c_tr = make_column_axis_id(x_lbls[ix + 1], y_lbls[iy + 1])
    if full_bay:
        axes = {c_bl, c_br, c_tl, c_tr}
    elif span_dir == "Y":
        axes = {c_bl, c_tl} if anchor == "Trái" else ({c_br, c_tr} if anchor == "Phải" else {c_bl, c_br, c_tl, c_tr})
    else:
        axes = {c_bl, c_br} if anchor == "Dưới" else ({c_tl, c_tr} if anchor == "Trên" else {c_bl, c_br, c_tl, c_tr})
    return axes, st_names


def _compute_stairwell_sync_sig(sw: Any) -> str:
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
        bool(getattr(sw, "has_landing_beam", True)),
        str(getattr(sw, "landing_dt_beam_id", "") or ""),
        str(getattr(sw, "dt_anchor", "Giữa") or "Giữa"),
    )
    return hashlib.md5(str(payload).encode("utf-8")).hexdigest()


def _compute_structural_sig_p4(info: ProjectInfo, layers: List[Any]) -> str:
    """Chữ ký kết cấu khớp 100% với _compute_structural_model_sig ở Bước 3."""
    info_dict = info.to_dict()
    for meta_k in ("project_name", "location", "client_name", "engineer_name", "created_at"):
        info_dict.pop(meta_k, None)
    if isinstance(info_dict.get("soil"), dict):
        info_dict["soil"] = {
            k: v
            for k, v in info_dict["soil"].items()
            if k not in ("tie_beam_rebar_count", "tie_beam_rebar_diam_mm")
        }
    layer_sig = (
        [asdict(l) if hasattr(l, "__dataclass_fields__") else str(l) for l in layers]
        if layers is not None
        else []
    )
    raw = json.dumps({"project": info_dict, "layers": layer_sig}, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.md5(raw).hexdigest()


def design_neck_columns_and_tie_beams(
    info: ProjectInfo,
    full_res: Any,
    ground_column_results: List[Dict[str, Any]],
    psi_val: float = 0.8,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Thiết kế cốt thép tự động cho 2 cấu kiện ngầm từ nội lực bao FEM Bước 3:
    1. Cổ móng (CM-...): nén lệch tâm xiên 2 phương & tự động khống chế thép chờ ≥ thép cột Tầng 1 cùng trục.
    2. Hệ Đà kiềng (DK-... tại cốt ±0.00): tính uốn + cắt theo TCVN 5574:2018.
    """
    import math as _m

    first_st_name = info.stories[0].name if info.stories else "Tầng 1"
    t1_col_by_axis: Dict[str, Dict[str, Any]] = {}
    for cr in ground_column_results or []:
        if cr.get("story_name") == first_st_name and cr.get("axis_label"):
            t1_col_by_axis[str(cr["axis_label"])] = cr

    neck_results: List[Dict[str, Any]] = []
    for nk_env in getattr(full_res, "all_neck_column_envelopes", None) or []:
        rec = _design_column_two_directions(nk_env, info, psi_val)
        ax_l = str(rec.get("axis_label", "") or "")
        t1_ref = t1_col_by_axis.get(ax_l)
        if t1_ref is not None:
            as_nk = float(rec.get("As_total_prov_mm2", 0.0) or 0.0)
            as_t1 = float(t1_ref.get("As_total_prov_mm2", 0.0) or 0.0)
            d_nk = int(rec.get("rebar_diam_mm", 16) or 16)
            d_t1 = int(t1_ref.get("rebar_diam_mm", 16) or 16)
            c_nk = int(rec.get("rebar_count", 4) or 4)
            c_t1 = int(t1_ref.get("rebar_count", 4) or 4)
            if as_t1 > as_nk + 1e-3 or (d_t1 > d_nk and c_t1 >= c_nk):
                rec["rebar_count"] = c_t1
                rec["rebar_diam_mm"] = d_t1
                rec["rebar_label"] = str(t1_ref.get("rebar_label", f"{c_t1}Ø{d_t1}"))
                rec["As_total_prov_mm2"] = round(as_t1, 1)
                area_c = max(float(rec.get("b_mm", 200)) * float(rec.get("h_mm", 300)), 1.0)
                rec["mu_total_pct"] = round(100.0 * as_t1 / area_c, 2)
                rec["sync_note"] = f"Đồng bộ ≥ cột {first_st_name} ({rec['rebar_label']})"
            else:
                _nk_lbl = str(rec.get("story_name", "Cổ móng") or "Cổ móng")
                rec["sync_note"] = f"Theo nội lực {_nk_lbl} (≥ cột {first_st_name})"
        else:
            _nk_lbl = str(rec.get("story_name", "Cổ móng") or "Cổ móng")
            rec["sync_note"] = f"Theo nội lực {_nk_lbl}"
        neck_results.append(rec)

    from config.materials import get_rebar
    from models.project_model import get_tie_beam_role_meta

    tb_meta = get_tie_beam_role_meta(info)
    rb_mat = get_rebar(info.materials.main_rebar_grade)
    Rs_tie = max(210.0, float(getattr(rb_mat, "Rs_MPa", getattr(rb_mat, "Rs", 350.0))))

    # Tra phản lực chân cột FEM để tính lực giằng dọc trục đài cọc N_tie = max(|V_chân|, 0.10*N_max)
    sup_envs = list(getattr(full_res, "all_support_envelopes", None) or [])
    max_sup_N = max((float(getattr(s, "N_max_kN", 0.0) or 0.0) for s in sup_envs), default=0.0)
    max_sup_V = max((abs(float(getattr(s, "V_max_kN", 0.0) or 0.0)) for s in sup_envs), default=0.0)
    max_sup_M = max((abs(float(getattr(s, "M_max_kNm", 0.0) or 0.0)) for s in sup_envs), default=0.0)

    tie_results: List[Dict[str, Any]] = []
    best_cnt_sol, best_d_sol = 4, 16
    for dk_env in getattr(full_res, "all_tie_beam_envelopes", None) or []:
        ax_txt = str(getattr(dk_env, "axis_label", "") or "")
        ax_tok = ax_txt.replace("Trục", "").strip()
        rel_sups = [s for s in sup_envs if ax_tok and ax_tok in str(getattr(s, "axis_label", "")).split("-")]
        n_ref = max((float(getattr(s, "N_max_kN", 0.0) or 0.0) for s in rel_sups), default=max_sup_N)
        v_ref = max((abs(float(getattr(s, "V_max_kN", 0.0) or 0.0)) for s in rel_sups), default=max_sup_V)
        m_ref = max((abs(float(getattr(s, "M_max_kNm", 0.0) or 0.0)) for s in rel_sups), default=max_sup_M)

        n_tie_kN = round(max(v_ref, 0.10 * n_ref), 1) if tb_meta["has_foundation_tie"] else round(v_ref, 1)
        m_extra_end = round(0.35 * m_ref, 2) if tb_meta["has_foundation_tie"] else 0.0

        m_left_des = max(float(dk_env.M_left_neg_kNm or 0.0), m_extra_end)
        m_right_des = max(float(dk_env.M_right_neg_kNm or 0.0), m_extra_end)
        m_mid_des = float(dk_env.M_mid_pos_kNm or 0.0)

        d_dk = design_beam(
            beam_id=dk_env.member_id,
            story_name=tb_meta["level_desc"],
            span_m=dk_env.span_m,
            b_mm=dk_env.b_mm,
            h_mm=dk_env.h_mm,
            M_left_neg_kNm=m_left_des,
            M_mid_pos_kNm=m_mid_des,
            M_right_neg_kNm=m_right_des,
            V_max_kN=dk_env.V_max_kN,
            concrete_grade=info.materials.concrete_grade,
            main_rebar_grade=info.materials.main_rebar_grade,
            stirrup_rebar_grade=info.materials.stirrup_rebar_grade,
            M_left_pos_kNm=getattr(dk_env, "M_left_pos_kNm", 0.0),
            M_right_pos_kNm=getattr(dk_env, "M_right_pos_kNm", 0.0),
        ).to_dict()

        as_tie_req = round((n_tie_kN * 1000.0) / Rs_tie, 1) if n_tie_kN > 0 else 0.0
        if as_tie_req > 0.0:
            top_prov = min(
                float((d_dk.get("top_left") or {}).get("As_prov_mm2", 0.0) or 0.0),
                float((d_dk.get("top_right") or {}).get("As_prov_mm2", 0.0) or 0.0),
            )
            bot_prov = float((d_dk.get("bot_mid") or {}).get("As_prov_mm2", 0.0) or 0.0)
            if (top_prov + bot_prov) < as_tie_req:
                need_each = as_tie_req / 2.0
                cand_bars = [(2, 16), (2, 18), (3, 16), (2, 20), (3, 18), (3, 20), (4, 18), (4, 20), (4, 22)]
                chosen_n, chosen_d = 4, 22
                for cn, cd in cand_bars:
                    if cn * _m.pi * (cd ** 2) / 4.0 >= need_each:
                        chosen_n, chosen_d = cn, cd
                        break
                new_as = round(chosen_n * _m.pi * (chosen_d ** 2) / 4.0, 1)
                new_lbl = f"{chosen_n}Ø{chosen_d}"
                for sec_k in ("top_left", "bot_mid", "top_right"):
                    sec = d_dk.get(sec_k)
                    if isinstance(sec, dict) and float(sec.get("As_prov_mm2", 0.0) or 0.0) < new_as:
                        sec["main_count"] = chosen_n
                        sec["main_diam_mm"] = chosen_d
                        sec["add_count"] = 0
                        sec["add_diam_mm"] = 0
                        sec["As_prov_mm2"] = new_as
                        sec["rebar_label"] = new_lbl

        d_dk["M_left_neg_kNm"] = round(float((d_dk.get("top_left") or {}).get("moment_kNm", m_left_des) or 0.0), 2)
        d_dk["M_mid_pos_kNm"] = round(float((d_dk.get("bot_mid") or {}).get("moment_kNm", m_mid_des) or 0.0), 2)
        d_dk["M_right_neg_kNm"] = round(float((d_dk.get("top_right") or {}).get("moment_kNm", m_right_des) or 0.0), 2)
        d_dk["V_max_kN"] = round(float((d_dk.get("shear") or {}).get("V_max_kN", dk_env.V_max_kN) or 0.0), 2)
        d_dk["beam_type"] = tb_meta["display_name"]
        d_dk["tie_role_code"] = tb_meta["short_code"]
        d_dk["tie_placement"] = tb_meta["placement"]
        d_dk["axis_label"] = ax_txt
        d_dk["N_tie_kN"] = n_tie_kN
        d_dk["As_tie_req_mm2"] = as_tie_req
        d_dk["design_basis"] = (
            "FEM khung 2D + mô-men/lực giằng đài cọc (0.10·N_max)"
            if tb_meta["has_foundation_tie"]
            else "FEM khung phẳng 2D (tải tường + uốn khung cốt ±0.00)"
        )
        tie_results.append(d_dk)

        tl = d_dk.get("top_left") or {}
        bm = d_dk.get("bot_mid") or {}
        tr = d_dk.get("top_right") or {}
        c_top = max(int(tl.get("main_count", 2) or 2) + int(tl.get("add_count", 0) or 0), int(tr.get("main_count", 2) or 2) + int(tr.get("add_count", 0) or 0))
        c_bot = int(bm.get("main_count", 2) or 2) + int(bm.get("add_count", 0) or 0)
        c_tot = max(4, c_top + c_bot)
        d_max = max(int(tl.get("main_diam_mm", 14) or 14), int(bm.get("main_diam_mm", 14) or 14), int(tr.get("main_diam_mm", 14) or 14))
        if c_tot * (d_max ** 2) > best_cnt_sol * (best_d_sol ** 2):
            best_cnt_sol, best_d_sol = c_tot, d_max

    if tie_results and getattr(info, "soil", None) is not None:
        info.soil.tie_beam_rebar_count = int(best_cnt_sol)
        info.soil.tie_beam_rebar_diam_mm = int(best_d_sol)

    return neck_results, tie_results
