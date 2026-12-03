"""
Lõi phân tách Dầm đơn (1 nhịp) vs Dầm liên tục (N nhịp), thống nhất cốt thép chạy suốt
toàn tuyến & hợp nhất tính toán cốt thép tại các Gối giữa theo TCVN 5574:2018.
"""

import math
from typing import Any, Dict, List, Optional, Tuple

from core.design.rebar_spacing_check import check_beam_rebar_layout_tcvn
from core.design.rebar_user_check import (
    _calc_flexural_capacity_kNm,
    _get_mat_params,
    bar_area_mm2,
    format_beam_bars_label,
)
from models.project_model import ProjectInfo, StoryBeam, make_beam_full_id

_CANDIDATE_DIAMS = [12, 14, 16, 18, 20, 22, 25]


def _nearest_grid_label(val: float, coords: List[float], labels: List[str]) -> Optional[str]:
    for c, lbl in zip(coords, labels):
        if abs(val - float(c)) <= 0.08:
            return str(lbl)
    return None


def _resolve_support_name(
    x: float,
    y: float,
    orientation: str,
    info: ProjectInfo,
) -> str:
    x_lbl = _nearest_grid_label(x, info.grid.x_coords_m, info.grid.x_labels)
    y_lbl = _nearest_grid_label(y, info.grid.y_coords_m, info.grid.y_labels)
    if orientation == "X":
        return f"Trục {x_lbl}" if x_lbl else f"x={x:.2f}m"
    return f"Trục {y_lbl}" if y_lbl else f"y={y:.2f}m"


def _layer1_clear_ok(b_mm: float, n_bars: int, diam_mm: int, is_top: bool, d_stir: int = 8) -> bool:
    if n_bars <= 1:
        return True
    clear = (b_mm - 50.0 - 2.0 * d_stir - n_bars * diam_mm) / max(1, n_bars - 1)
    min_req = max(30.0, float(diam_mm)) if is_top else max(25.0, float(diam_mm))
    return clear >= min_req - 0.5


def _select_unified_continuous_bars(
    min_b_mm: float,
    main_pairs: List[Tuple[int, int]],
    is_top: bool,
    d_stir: int = 8,
) -> Tuple[int, int]:
    """
    Thống nhất số thanh & đường kính cốt thép chạy suốt toàn tuyến dầm liên tục:
    - Bảo đảm cùng đường kính và số thanh trên suốt tuyến dầm.
    - Kiểm tra khe hở thông thủy lớp 1 theo bề rộng dầm nhỏ nhất trên tuyến (TCVN 5574 §10.3.8).
    """
    if not main_pairs:
        return 2, 16
    # Chọn tổ hợp chạy suốt nhẹ nhất đạt diện tích lớn nhất trong main_pairs (tránh ghép mù max_c × max_d gây lãng phí)
    valid_pairs = [(max(2, int(c)), max(12, int(d))) for c, d in main_pairs if int(d) > 0]
    if not valid_pairs:
        return 2, 16
    target_as = max(bar_area_mm2(c, d) for c, d in valid_pairs)
    min_d_pref = min(d for _, d in valid_pairs)
    best_opt = None
    for n_cand in (2, 3, 4):
        for d_cand in _CANDIDATE_DIAMS:
            if d_cand < max(14, min_d_pref):
                continue
            as_c = bar_area_mm2(n_cand, d_cand)
            if as_c + 1e-3 < target_as:
                continue
            if not _layer1_clear_ok(min_b_mm, n_cand, d_cand, is_top=is_top, d_stir=d_stir):
                continue
            score = (as_c, n_cand, d_cand)
            if best_opt is None or score < best_opt[0]:
                best_opt = (score, n_cand, d_cand)
    if best_opt is not None:
        return best_opt[1], best_opt[2]
    # Fallback nếu tiết diện quá hẹp không xếp vừa lớp 1
    gov_c, gov_d = max(valid_pairs, key=lambda cd: bar_area_mm2(cd[0], cd[1]))
    cnt = min(gov_c, 3)
    while cnt > 2 and not _layer1_clear_ok(min_b_mm, cnt, gov_d, is_top=is_top, d_stir=d_stir):
        cnt -= 1
    return cnt, min(gov_d, 22)


def _select_extra_bars_for_zone(
    As_req_mm2: float,
    M_kNm: float,
    b_mm: float,
    h_mm: float,
    main_cnt: int,
    main_d: int,
    Rb: float,
    Rs: float,
    xi_R: float,
    is_top: bool,
    d_stir: int = 8,
) -> Tuple[int, int, float, float, bool]:
    """
    Chọn cốt thép tăng cường (add_count, add_diam) tối ưu bổ sung trên nền thép chạy suốt
    sao cho As_prov >= As_req, Mu >= M_kNm, xi <= xi_R và hợp lý thi công (đường kính gần main_d).
    Trả về: (add_cnt, add_d, As_prov, Mu_kNm, ok).
    """
    m_abs = abs(float(M_kNm or 0.0))
    as_req = max(0.0, float(As_req_mm2 or 0.0))
    as_main = bar_area_mm2(main_cnt, main_d)
    h0_1 = max(100.0, h_mm - 38.0)
    mu_1, xi_1, duct_1 = _calc_flexural_capacity_kNm(as_main, b_mm, h0_1, Rb, Rs, xi_R)
    if as_main + 1e-3 >= as_req and (m_abs <= 0.1 or mu_1 + 1e-3 >= m_abs) and duct_1:
        return 0, 0, as_main, mu_1, True

    # Danh sách đường kính ưu tiên gần với đường kính chạy suốt (±4 mm trước, rồi mở rộng)
    pref_diams = sorted(
        [d for d in _CANDIDATE_DIAMS if d >= 12],
        key=lambda d: (abs(d - main_d), d),
    )

    h0_2 = max(100.0, h_mm - 56.0)
    best: Optional[Tuple[float, int, int, int, float, float]] = None

    for ac in (1, 2, 3, 4):
        for ad in pref_diams:
            # Không đặt 1 thanh lẻ ở hàng 2 nếu hàng 1 không đủ chỗ nhét giữa
            lay_cand = check_beam_rebar_layout_tcvn(int(b_mm), int(h_mm), main_cnt, main_d, ac, ad, stirrup_diam_mm=d_stir, is_top=is_top)
            if not lay_cand.spacing_ok:
                continue
            fits_l1 = (lay_cand.layers_used == 1)
            as_tot = round(as_main + bar_area_mm2(ac, ad), 1)
            if as_tot + 1e-3 < as_req:
                continue
            h0_use = lay_cand.h0_eff_mm
            mu_cap, xi_v, duct = _calc_flexural_capacity_kNm(as_tot, b_mm, h0_use, Rb, Rs, xi_R)
            if (m_abs > 0.1 and mu_cap + 1e-3 < m_abs) or not duct:
                continue

            # Điểm ưu tiên: diện tích thép nhỏ nhất, ưu tiên đường kính bằng main_d và số thanh gọn (2 thanh)
            diam_pen = 0.0 if ad == main_d else (15.0 if abs(ad - main_d) <= 2 else 45.0)
            score = as_tot + diam_pen + (8.0 if ac == 1 and not fits_l1 else 0.0)
            if best is None or score < best[0]:
                best = (score, ac, ad, int(h0_use), as_tot, mu_cap)

    if best is not None:
        _, ac_b, ad_b, _, as_b, mu_b = best
        return ac_b, ad_b, as_b, mu_b, True

    # Fallback khi tiết diện quá nhỏ so với mô-men (giữ phương án lớn nhất và trả ok=False)
    ac_f, ad_f = 2, max(main_d, 20)
    as_f = round(as_main + bar_area_mm2(ac_f, ad_f), 1)
    mu_f, _, _ = _calc_flexural_capacity_kNm(as_f, b_mm, h0_2, Rb, Rs, xi_R)
    return ac_f, ad_f, as_f, mu_f, False


def _match_beam_geometry(
    info: ProjectInfo,
    beam_results: List[Dict[str, Any]],
) -> Dict[int, Dict[str, Any]]:
    """Ánh xạ từng phần tử trong beam_results sang hình học (x1, y1, x2, y2, phương, trục) từ info.stories."""
    story_beam_lookup: Dict[str, Tuple[int, StoryBeam]] = {}
    for s_idx, st_cfg in enumerate(info.stories):
        for bm in st_cfg.beams:
            if not bm.active:
                continue
            fid = make_beam_full_id(bm.label, s_idx)
            story_beam_lookup[fid] = (s_idx, bm)

    geo_map: Dict[int, Dict[str, Any]] = {}
    for idx, r in enumerate(beam_results):
        bid = str(r.get("beam_id", ""))
        matched = story_beam_lookup.get(bid)
        if matched is not None:
            s_idx, bm = matched
            x1, y1, x2, y2 = float(bm.x1_m), float(bm.y1_m), float(bm.x2_m), float(bm.y2_m)
            dx, dy = abs(x2 - x1), abs(y2 - y1)
            orient = "X" if dx >= dy else "Y"
            if orient == "X" and x1 > x2:
                x1, y1, x2, y2 = x2, y2, x1, y1
            elif orient == "Y" and y1 > y2:
                x1, y1, x2, y2 = x2, y2, x1, y1

            geo_map[idx] = {
                "story_index": s_idx,
                "story_name": str(r.get("story_name", info.stories[s_idx].name)),
                "beam_type": str(r.get("beam_type", bm.beam_type)),
                "orientation": orient,
                "line_coord": round(y1 if orient == "X" else x1, 3),
                "start_coord": round(x1 if orient == "X" else y1, 3),
                "end_coord": round(x2 if orient == "X" else y2, 3),
                "x1_m": x1,
                "y1_m": y1,
                "x2_m": x2,
                "y2_m": y2,
                "left_support": _resolve_support_name(x1, y1, orient, info),
                "right_support": _resolve_support_name(x2, y2, orient, info),
                "axis_label": str(r.get("axis_label", "")),
                "has_geo": True,
            }
        else:
            # Dự phòng khi không tìm thấy StoryBeam (ví dụ test đơn lẻ)
            geo_map[idx] = {
                "story_index": -1,
                "story_name": str(r.get("story_name", "")),
                "beam_type": str(r.get("beam_type", "Dầm chính")),
                "orientation": "X",
                "line_coord": float(idx * 100.0),
                "start_coord": 0.0,
                "end_coord": float(r.get("span_m", 4.0) or 4.0),
                "x1_m": 0.0,
                "y1_m": 0.0,
                "x2_m": float(r.get("span_m", 4.0) or 4.0),
                "y2_m": 0.0,
                "left_support": "Gối trái",
                "right_support": "Gối phải",
                "axis_label": str(r.get("axis_label", "")),
                "has_geo": False,
            }
    return geo_map


def group_beam_lines(
    info: ProjectInfo,
    beam_results: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Gom toàn bộ các nhịp dầm trong beam_results thành các Tuyến dầm (BeamLine):
    - Các nhịp thẳng hàng, cùng tầng, cùng loại dầm và nối tiếp nhau đầu-cuối (sai số <= 0.08m) -> 1 Tuyến Dầm liên tục.
    - Nhịp đứng độc lập (1 nhịp duy nhất) -> Tuyến Dầm đơn (1 nhịp).
    """
    if not beam_results:
        return []

    geo_map = _match_beam_geometry(info, beam_results)
    # Gom theo khóa đường thẳng: (story_name, beam_type, orientation, round(line_coord, 2))
    buckets: Dict[Tuple[str, str, str, float], List[int]] = {}
    for idx in range(len(beam_results)):
        g = geo_map[idx]
        key = (g["story_name"], g["beam_type"], g["orientation"], round(g["line_coord"], 2))
        buckets.setdefault(key, []).append(idx)

    lines_out: List[Dict[str, Any]] = []
    line_seq = 1

    for (st_name, b_type, orient, line_c), idxs in buckets.items():
        idxs_sorted = sorted(idxs, key=lambda i: (geo_map[i]["start_coord"], geo_map[i]["end_coord"]))
        # Tách chuỗi liên tiếp theo điều kiện nối đầu-cuối (nếu có ô trống tắt dầm ở giữa sẽ tự tách thành 2 tuyến riêng!)
        chains: List[List[int]] = []
        cur_chain: List[int] = [idxs_sorted[0]]
        for i_next in idxs_sorted[1:]:
            prev_end = geo_map[cur_chain[-1]]["end_coord"]
            next_start = geo_map[i_next]["start_coord"]
            if geo_map[cur_chain[-1]]["has_geo"] and geo_map[i_next]["has_geo"] and abs(next_start - prev_end) <= 0.08:
                cur_chain.append(i_next)
            else:
                chains.append(cur_chain)
                cur_chain = [i_next]
        chains.append(cur_chain)

        for chain in chains:
            n_sp = len(chain)
            is_cont = n_sp >= 2
            first_g = geo_map[chain[0]]
            last_g = geo_map[chain[-1]]
            first_r = beam_results[chain[0]]

            # Tên trục tuyến dễ đọc (vd: Trục 1, Trục A)
            axis_name = first_g["axis_label"].strip()
            if not axis_name:
                if orient == "X":
                    yl = _nearest_grid_label(line_c, info.grid.y_coords_m, info.grid.y_labels)
                    axis_name = f"Trục {yl}" if yl else f"y={line_c:.2f}m"
                else:
                    xl = _nearest_grid_label(line_c, info.grid.x_coords_m, info.grid.x_labels)
                    axis_name = f"Trục {xl}" if xl else f"x={line_c:.2f}m"

            short_prefix = "DLT" if is_cont else "DDON"
            st_tag = f"T{first_g['story_index'] + 1}" if first_g["story_index"] >= 0 else st_name
            line_id = f"{short_prefix}-{first_r['beam_id']}" if not is_cont else f"{short_prefix}-{st_tag}-{axis_name.replace(' ', '')}-{line_seq}"
            span_range = f"{first_g['left_support']} → {last_g['right_support']}"
            total_len = round(sum(float(beam_results[i].get("span_m", 0.0) or 0.0) for i in chain), 2)

            lines_out.append(
                {
                    "line_id": line_id,
                    "story_name": st_name,
                    "story_index": first_g["story_index"],
                    "beam_type": b_type,
                    "orientation": orient,
                    "axis_name": axis_name,
                    "span_range_label": span_range,
                    "is_continuous": is_cont,
                    "continuity_label": f"Dầm liên tục ({n_sp} nhịp)" if is_cont else "Dầm đơn (1 nhịp)",
                    "n_spans": n_sp,
                    "total_length_m": total_len,
                    "indices": chain,
                    "spans": [beam_results[i] for i in chain],
                    "geos": [geo_map[i] for i in chain],
                }
            )
            line_seq += 1

    return lines_out


def apply_continuous_beam_design_rules(
    info: ProjectInfo,
    beam_results: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Phân tách & áp dụng đầy đủ quy tắc tính toán + bố trí cốt thép TCVN 5574:2018 cho:
    - Dầm đơn (1 nhịp): Neo bẻ mỏ 90° ở cả 2 gối biên, giữ đúng bố trí độc lập.
    - Dầm liên tục (N >= 2 nhịp):
      1) Thống nhất cốt thép chạy suốt trên & dưới trên toàn bộ N nhịp.
      2) Hợp nhất mô-men âm tại mỗi gối giữa M_gối = max(|M_phải,k|, |M_trái,k+1|), tính lại & bố trí
         chung 1 nhóm thép tăng cường gối giữa chạy thẳng xuyên cột sang 2 bên (L_k/3 + b_cột + L_{k+1}/3).
      3) Tối ưu lại thép tăng cường tại 2 gối biên & giữa từng nhịp trên nền thép chạy suốt đã thống nhất.
      4) Gắn metadata đầy đủ lên từng bản ghi beam_results để Bước 4, Bản vẽ 2D & BBS sử dụng đồng bộ.
    """
    if not beam_results:
        return []

    mat = _get_mat_params(
        info.materials.concrete_grade,
        info.materials.main_rebar_grade,
        info.materials.stirrup_rebar_grade,
    )
    Rb, Rs, xi_R = mat["Rb"], mat["Rs"], mat["xi_R"]
    lines = group_beam_lines(info, beam_results)

    for ln in lines:
        spans: List[Dict[str, Any]] = ln["spans"]
        geos: List[Dict[str, Any]] = ln["geos"]
        n_sp = ln["n_spans"]
        is_cont = ln["is_continuous"]

        # Gắn nhãn nhận diện Dầm đơn / Dầm liên tục & tên gối cho mọi nhịp
        for k, (sp, g) in enumerate(zip(spans, geos)):
            sp["beam_line_id"] = ln["line_id"]
            sp["beam_line_title"] = f"{ln['axis_name']} ({ln['span_range_label']})"
            sp["is_continuous"] = is_cont
            sp["continuity_type"] = ln["continuity_label"]
            sp["span_index_in_line"] = k
            sp["total_spans_in_line"] = n_sp
            sp["left_support_name"] = g["left_support"]
            sp["right_support_name"] = g["right_support"]
            sp["left_support_type"] = "Gối biên" if k == 0 else "Gối giữa"
            sp["right_support_type"] = "Gối biên" if k == n_sp - 1 else "Gối giữa"
            sp["cutoff_left_m"] = round(float(sp.get("span_m", 4.0) or 4.0) / 3.0, 2)
            sp["cutoff_right_m"] = round(float(sp.get("span_m", 4.0) or 4.0) / 3.0, 2)

        if not is_cont:
            spans[0]["continuity_note"] = "Dầm đơn 1 nhịp: thép trên & dưới neo bẻ mỏ 90° vào 2 cột biên."
            continue

        # ======================================================================
        # QUY TẮC THIẾT KẾ & BỐ TRÍ THÉP CHO DẦM LIÊN TỤC (N >= 2 NHỊP)
        # ======================================================================
        min_b = min(float(sp.get("b_mm", 200)) for sp in spans)

        top_main_pairs = [
            (int(sp["top_left"].get("main_count", 2)), int(sp["top_left"].get("main_diam_mm", 16)))
            for sp in spans
        ] + [
            (int(sp["top_right"].get("main_count", 2)), int(sp["top_right"].get("main_diam_mm", 16)))
            for sp in spans
        ]
        bot_main_pairs = [
            (int(sp["bot_mid"].get("main_count", 2)), int(sp["bot_mid"].get("main_diam_mm", 16)))
            for sp in spans
        ]

        max_d_stir = max(
            (int((sp.get("shear") or {}).get("stirrup_diam_mm", (sp.get("shear") or {}).get("diam_mm", 8)) or 8) for sp in spans),
            default=8,
        )
        uni_top_c, uni_top_d = _select_unified_continuous_bars(min_b, top_main_pairs, is_top=True, d_stir=max_d_stir)
        uni_bot_c, uni_bot_d = _select_unified_continuous_bars(min_b, bot_main_pairs, is_top=False, d_stir=max_d_stir)

        def _update_zone(zone_dict: Dict[str, Any], b_mm: float, h_mm: float, mc: int, md: int, ac: int, ad: int, as_p: float, mu_c: float, ok_z: bool, is_top_z: bool = True) -> None:
            lay = check_beam_rebar_layout_tcvn(int(b_mm), int(h_mm), int(mc), int(md), int(ac), int(ad) if int(ac) > 0 else 0, stirrup_diam_mm=max_d_stir, is_top=is_top_z)
            h0_real = max(100.0, lay.h0_eff_mm)
            mu_real, xi_real, duct_real = _calc_flexural_capacity_kNm(as_p, b_mm, h0_real, Rb, Rs, xi_R)
            m_req_z = abs(float(zone_dict.get("governing_shared_M_kNm", zone_dict.get("moment_kNm", zone_dict.get("M_kNm", 0.0))) or 0.0))
            ok_real = bool(ok_z) and lay.spacing_ok and duct_real and (m_req_z <= 0.1 or mu_real + 1e-3 >= m_req_z)
            zone_dict["main_count"] = int(mc)
            zone_dict["main_diam_mm"] = int(md)
            zone_dict["add_count"] = int(ac)
            zone_dict["add_diam_mm"] = int(ad) if int(ac) > 0 else 0
            zone_dict["As_prov_mm2"] = round(as_p, 1)
            lbl_z = format_beam_bars_label(mc, md, ac, ad)
            zone_dict["rebar_label"] = f"{lbl_z} (2 lớp)" if (lay.layers_used == 2 and "2 lớp" not in lbl_z) else lbl_z
            zone_dict["add_in_layer1"] = (lay.layers_used == 1)
            zone_dict["h0_eff_mm"] = lay.h0_eff_mm
            zone_dict["clear_spacing_mm"] = lay.clear_spacing_l1_mm
            zone_dict["rebar_layers"] = lay.layers_used
            zone_dict["spacing_ok"] = lay.spacing_ok
            zone_dict["mu_pct"] = round(100.0 * as_p / max(b_mm * h0_real, 1.0), 2)
            zone_dict["Mu_kNm"] = round(mu_real, 2)
            zone_dict["ok"] = ok_real

        # 1) Tính & thống nhất cho từng GỐI GIỮA k (nối giữa nhịp k-1 bên trái và nhịp k bên phải)
        for k in range(1, n_sp):
            sp_l = spans[k - 1]
            sp_r = spans[k]
            zr_l = sp_l["top_right"]
            zl_r = sp_r["top_left"]

            m_l = abs(float(zr_l.get("moment_kNm", zr_l.get("M_kNm", 0.0)) or 0.0))
            m_r = abs(float(zl_r.get("moment_kNm", zl_r.get("M_kNm", 0.0)) or 0.0))
            m_gov = max(m_l, m_r)
            as_req_gov = max(float(zr_l.get("As_req_mm2", 0.0) or 0.0), float(zl_r.get("As_req_mm2", 0.0) or 0.0))

            b_eff = min(float(sp_l["b_mm"]), float(sp_r["b_mm"]))
            h_eff = min(float(sp_l["h_mm"]), float(sp_r["h_mm"]))
            ac, ad, as_p, mu_c, ok_sup = _select_extra_bars_for_zone(
                as_req_gov, m_gov, b_eff, h_eff, uni_top_c, uni_top_d, Rb, Rs, xi_R, is_top=True
            )

            # Ghi đồng bộ cùng 1 tổ hợp thép mũ gối giữa cho cả 2 phía cột
            zr_l["As_req_mm2"] = round(as_req_gov, 1)
            zl_r["As_req_mm2"] = round(as_req_gov, 1)
            zr_l["governing_shared_M_kNm"] = round(m_gov, 2)
            zl_r["governing_shared_M_kNm"] = round(m_gov, 2)
            _update_zone(zr_l, float(sp_l["b_mm"]), float(sp_l["h_mm"]), uni_top_c, uni_top_d, ac, ad, as_p, mu_c, ok_sup)
            _update_zone(zl_r, float(sp_r["b_mm"]), float(sp_r["h_mm"]), uni_top_c, uni_top_d, ac, ad, as_p, mu_c, ok_sup)

        # 2) Cập nhật 2 GỐI BIÊN (gối trái của nhịp đầu & gối phải của nhịp cuối) theo thép chạy suốt trên đã thống nhất
        for sp_end, z_key in ((spans[0], "top_left"), (spans[-1], "top_right")):
            z_e = sp_end[z_key]
            m_e = abs(float(z_e.get("moment_kNm", z_e.get("M_kNm", 0.0)) or 0.0))
            as_e = float(z_e.get("As_req_mm2", 0.0) or 0.0)
            ac, ad, as_p, mu_c, ok_e = _select_extra_bars_for_zone(
                as_e, m_e, float(sp_end["b_mm"]), float(sp_end["h_mm"]), uni_top_c, uni_top_d, Rb, Rs, xi_R, is_top=True
            )
            _update_zone(z_e, float(sp_end["b_mm"]), float(sp_end["h_mm"]), uni_top_c, uni_top_d, ac, ad, as_p, mu_c, ok_e)

        # Bảo vệ thép dưới chạy suốt neo cột cho các nhịp có gió đảo dấu M+ tại gối
        as_uni_bot = bar_area_mm2(uni_bot_c, uni_bot_d)
        need_bot_sup_as = 0.0
        for sp in spans:
            m_pos_sup = max(
                abs(float(sp.get("M_left_pos_kNm", 0.0) or 0.0)),
                abs(float(sp.get("M_right_pos_kNm", 0.0) or 0.0)),
            )
            if m_pos_sup > 1e-3:
                h0_sp = max(100.0, float(sp["h_mm"]) - 43.0)
                am_sp = (m_pos_sup * 1e6) / max(Rb * float(sp["b_mm"]) * (h0_sp ** 2), 1.0)
                if am_sp <= xi_R * (1.0 - 0.5 * xi_R):
                    xi_sp = 1.0 - math.sqrt(max(0.0, 1.0 - 2.0 * am_sp))
                    as_sp = (xi_sp * Rb * float(sp["b_mm"]) * h0_sp) / max(Rs, 1.0)
                    need_bot_sup_as = max(need_bot_sup_as, as_sp)
        if need_bot_sup_as > as_uni_bot + 1e-3:
            uni_bot_c, uni_bot_d = _select_unified_continuous_bars(
                min_b,
                bot_main_pairs + [(2, d) for d in _CANDIDATE_DIAMS if bar_area_mm2(2, d) >= need_bot_sup_as][:1]
                + [(3, d) for d in _CANDIDATE_DIAMS if bar_area_mm2(3, d) >= need_bot_sup_as][:1],
                is_top=False,
                d_stir=max_d_stir,
            )

        # 3) Cập nhật THÉP DƯỚI GIỮA NHỊP của từng nhịp theo thép chạy suốt dưới đã thống nhất
        for sp in spans:
            z_b = sp["bot_mid"]
            m_b = abs(float(z_b.get("moment_kNm", z_b.get("M_kNm", 0.0)) or 0.0))
            as_b = float(z_b.get("As_req_mm2", 0.0) or 0.0)
            ac, ad, as_p, mu_c, ok_b = _select_extra_bars_for_zone(
                as_b, m_b, float(sp["b_mm"]), float(sp["h_mm"]), uni_bot_c, uni_bot_d, Rb, Rs, xi_R, is_top=False
            )
            _update_zone(z_b, float(sp["b_mm"]), float(sp["h_mm"]), uni_bot_c, uni_bot_d, ac, ad, as_p, mu_c, ok_b, is_top_z=False)

            # Cập nhật lại kết luận đạt/không đạt cho nhịp sau đồng bộ
            flex_ok = bool(sp["top_left"].get("ok", True)) and bool(sp["bot_mid"].get("ok", True)) and bool(sp["top_right"].get("ok", True))
            shear_ok = bool(sp.get("shear", {}).get("ok", True))
            torsion_ok = bool((sp.get("torsion") or {}).get("ok", True))
            sp["overall_status"] = "ĐẠT" if (flex_ok and shear_ok and torsion_ok) else "KHÔNG ĐẠT"
            sp["unified_top_main"] = f"{uni_top_c}Ø{uni_top_d}"
            sp["unified_bot_main"] = f"{uni_bot_c}Ø{uni_bot_d}"
            sp["continuity_note"] = (
                f"Dầm liên tục {n_sp} nhịp ({ln['span_range_label']}): chạy suốt trên {uni_top_c}Ø{uni_top_d}, "
                f"chạy suốt dưới {uni_bot_c}Ø{uni_bot_d}; gối giữa hợp nhất M_max & cắt L/3 xuyên cột."
            )

    return lines
