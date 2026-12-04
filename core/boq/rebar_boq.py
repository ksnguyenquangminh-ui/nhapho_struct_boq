"""Thống kê chi tiết khối lượng cốt thép (kg) đồng bộ từng cấu kiện (Cột giật cấp, DC/DD/DP, Sàn/BC, Móng, Thang, Lanh tô)."""

import math
import re
from typing import Dict, List, Tuple

from config.boq_norms import MIN_CONCRETE_COVER_MM, REBAR_DETAILING_NORMS
from config.rebar_catalog import REBAR_CATALOG, get_rebar_weight_kg
from core.boq import (
    BOQLineItem,
    BOQSettings,
    apply_waste,
    get_effective_foundations,
    get_grid_counts_and_lengths,
    get_story_beams_detailed,
    get_story_columns_detailed,
    get_story_slabs_detailed,
    get_effective_neck_height_m,
    get_ground_slab_boq_details,
    get_sub_columns_detailed,
    get_substructure_boq_details,
    get_tie_beam_lengths,
)
from models.project_model import ProjectInfo, get_story_slab_level_name
from models.result_model import ProjectResults


def _waste_for_diam(diam_mm: int, settings: BOQSettings) -> float:
    return settings.waste_rebar_small_pct if diam_mm <= 10 else settings.waste_rebar_large_pct


def _lap_multiplier(diam_mm: int, is_tension: bool = True) -> float:
    """Hệ số tăng chiều dài do nối chồng trên cây thép chuẩn 11.7m."""
    stock_m = REBAR_DETAILING_NORMS["stock_bar_length_m"]
    factor = (
        REBAR_DETAILING_NORMS["lap_tension_factor"]
        if is_tension
        else REBAR_DETAILING_NORMS["lap_compression_factor"]
    )
    lap_m = factor * (diam_mm / 1000.0)
    return 1.0 + (lap_m / stock_m)


def _stirrup_unit_length_m(b_mm: int, h_mm: int, cover_mm: int, d_stir_mm: int) -> float:
    """Chu vi 1 vòng đai chữ nhật cộng 2 đầu móc 135 độ (mỗi móc >= max(10d, 75mm))."""
    hook_mm = max(
        REBAR_DETAILING_NORMS["stirrup_hook_factor"] * d_stir_mm,
        REBAR_DETAILING_NORMS["stirrup_hook_min_mm"],
    )
    inner_b = max(50.0, b_mm - 2.0 * cover_mm)
    inner_h = max(50.0, h_mm - 2.0 * cover_mm)
    return (2.0 * (inner_b + inner_h) + 2.0 * hook_mm) / 1000.0


def _parse_mesh_label(label: str, default_d: int = 10, default_s: int = 150) -> Tuple[int, int]:
    """Trích đường kính và bước thép từ nhãn như 'Ø10a150 (2 lớp)'."""
    m = re.search(r"[Ø∅](\d+)\s*a\s*(\d+)", label or "")
    if m:
        return int(m.group(1)), int(m.group(2))
    return default_d, default_s


def _parse_stirrup_label(label: str, default_d: int = 8, default_s1: int = 100, default_s2: int = 200) -> Tuple[int, int, int]:
    """Trích đường kính và bước đai gối/giữa từ nhãn 'Ø8a100/200' hoặc 'Ø6a150'."""
    m = re.search(r"[Ø∅](\d+)\s*a\s*(\d+)(?:/(\d+))?", label or "")
    if m:
        d = int(m.group(1))
        s1 = int(m.group(2))
        s2 = int(m.group(3)) if m.group(3) else s1
        return d, s1, s2
    return default_d, default_s1, default_s2


def _parse_bar_groups(label: str, fallback: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
    """
    Trích danh sách nhóm thanh thép dọc (số lượng, đường kính mm) từ chuỗi kết quả Bước 4,
    ví dụ '2Ø14', '3Ø18 + 3Ø18', 'Trên 3Ø16 | Dưới 3Ø18 | Đai Ø8a150' (tự bỏ qua thép đai có 'a...').
    """
    matches = re.findall(r"(\d+)\s*[Ø∅]\s*(\d+)(?!\s*a\d)", label or "")
    if matches:
        return [(int(n), int(d)) for n, d in matches if int(n) > 0 and int(d) in REBAR_CATALOG]
    return list(fallback)


def calc_rebar_boq(
    info: ProjectInfo,
    results: ProjectResults,
    settings: BOQSettings,
) -> Tuple[List[BOQLineItem], Dict[str, float]]:
    """
    Tính chi tiết cốt thép toàn công trình (kg) cho từng cấu kiện thực tế và cộng dồn theo đường kính.
    Trả về: (danh sách BOQLineItem, { 'Ø6': kg_gross, 'Ø8': kg_gross, ... }).
    """
    items: List[BOQLineItem] = []
    by_diam_net: Dict[int, float] = {}
    grid = get_grid_counts_and_lengths(info)
    founds = get_effective_foundations(info, results)

    def add_bar(diam_mm: int, total_length_m: float, bucket: Dict[int, float]) -> None:
        if diam_mm not in REBAR_CATALOG or total_length_m <= 0:
            return
        w_kg = get_rebar_weight_kg(diam_mm, total_length_m)
        bucket[diam_mm] = bucket.get(diam_mm, 0.0) + w_kg
        by_diam_net[diam_mm] = by_diam_net.get(diam_mm, 0.0) + w_kg

    def commit_element_row(story_name: str, element_name: str, bucket: Dict[int, float], note: str) -> None:
        net_tot = sum(bucket.values())
        if net_tot <= 0:
            return
        gross_tot = sum(w * (1.0 + _waste_for_diam(d, settings) / 100.0) for d, w in bucket.items())
        eff_waste = round(((gross_tot / net_tot) - 1.0) * 100.0, 2)
        items.append(
            BOQLineItem(
                category="Cốt thép",
                story_name=story_name,
                element_name=element_name,
                unit="kg",
                net_qty=round(net_tot, 1),
                waste_pct=eff_waste,
                gross_qty=round(gross_tot, 1),
                formula_note=note,
            )
        )

    # --- 1. CỐT THÉP MÓNG (đọc đúng lưới đáy + thép dầm móng băng thiết kế Bước 4) ---
    b_found: Dict[int, float] = {}
    for f in founds:
        L_m, B_m, H_m = float(f["L_m"]), float(f["B_m"]), float(f["H_m"])
        dx_lbl, sx_lbl = _parse_mesh_label(str(f.get("rebar_x_label", "")), int(f.get("rebar_x_diam_mm", 12)), int(f.get("rebar_x_spacing_mm", 150)))
        dy_lbl, sy_lbl = _parse_mesh_label(str(f.get("rebar_y_label", "")), int(f.get("rebar_y_diam_mm", 12)), int(f.get("rebar_y_spacing_mm", 150)))
        dx, sx = dx_lbl, max(0.05, sx_lbl / 1000.0)
        dy, sy = dy_lbl, max(0.05, sy_lbl / 1000.0)
        hook_end = 0.25

        n_x = math.floor((B_m - 0.1) / sx) + 1
        n_y = math.floor((L_m - 0.1) / sy) + 1
        add_bar(dx, n_x * (L_m - 0.08 + 2.0 * hook_end) * _lap_multiplier(dx, True), b_found)
        add_bar(dy, n_y * (B_m - 0.08 + 2.0 * hook_end) * _lap_multiplier(dy, True), b_found)

        if f.get("foundation_type") == "Móng cọc ép" and H_m >= 0.6:
            from core.design.foundation_design import ensure_pile_cap_cage_fields
            ensure_pile_cap_cage_fields(f)
            dtx = int(f.get("top_rebar_x_diam_mm", 10) or 10)
            stx = max(0.08, int(f.get("top_rebar_x_spacing_mm", 200) or 200) / 1000.0)
            dty = int(f.get("top_rebar_y_diam_mm", 10) or 10)
            sty = max(0.08, int(f.get("top_rebar_y_spacing_mm", 200) or 200) / 1000.0)
            nx_t = math.floor((B_m - 0.1) / stx) + 1
            ny_t = math.floor((L_m - 0.1) / sty) + 1
            add_bar(dtx, nx_t * (L_m - 0.08 + 2.0 * hook_end), b_found)
            add_bar(dty, ny_t * (B_m - 0.08 + 2.0 * hook_end), b_found)
            sh_d = int(f.get("side_hoop_diam_mm", 10) or 10)
            sh_ly = int(f.get("side_hoop_layers", 2) or 2)
            if sh_ly > 0:
                add_bar(sh_d, sh_ly * (2.0 * (L_m + B_m - 0.2) + 0.30), b_found)
            n_p_c = max(1, int(f.get("pile_count", 2) or 2))
            pd_d = int(f.get("pile_dowel_diam_mm", 16) or 16)
            pd_c = int(f.get("pile_dowel_count_per_pile", 4) or 4)
            pd_l = (int(f.get("pile_dowel_anchor_mm", 560) or 560) * 1.4) / 1000.0
            add_bar(pd_d, n_p_c * pd_c * pd_l, b_found)
            ch_d = int(f.get("chair_bar_diam_mm", 12) or 12)
            ch_c = int(f.get("chair_bar_count", 4) or 4)
            add_bar(ch_d, ch_c * (0.25 + 2.0 * max(0.2, H_m - 0.18)), b_found)

        if f.get("foundation_type") == "Móng băng":
            b_bm = int(f.get("beam_b_mm", 300))
            h_bm = int(f.get("beam_h_mm", 600))
            extra_lbl = str(f.get("extra_beam_rebar", "") or "")
            bar_groups = _parse_bar_groups(extra_lbl, [(6, 18)])
            for n_bar, d_bar in bar_groups:
                add_bar(d_bar, float(n_bar) * L_m * _lap_multiplier(d_bar, True), b_found)
            d_st_mb, s_mb_1, _ = _parse_stirrup_label(extra_lbl, 8, 150, 150)
            n_st = math.ceil(L_m / max(s_mb_1 / 1000.0, 0.05)) + 1
            add_bar(d_st_mb, n_st * _stirrup_unit_length_m(b_bm, h_bm, 40, d_st_mb), b_found)

    commit_element_row(
        "Phần Móng",
        f"Cốt thép {info.soil.foundation_type} ({len(founds)} cấu kiện)",
        b_found,
        "Lưới thép đáy 2 phương + bẻ mỏ đầu + lưới trên đài cọc / thép dầm móng băng theo Bước 4",
    )

    # --- 2. CỐT THÉP CỘT TẦNG HẦM (CH-...) HOẶC CỔ CỘT & ĐÀ KIỀNG ---
    sub_cols, has_bm_rb, sub_col_lbl = get_sub_columns_detailed(info, results, settings)
    t1_cols = sub_cols
    b_neck: Dict[int, float] = {}
    avg_H_found = (sum((float(f.get("beam_h_mm", 600)) / 1000.0) if f.get("foundation_type") == "Móng băng" else float(f["H_m"]) for f in founds) / len(founds)) if founds else 0.6
    h_neck_m = get_effective_neck_height_m(info, avg_H_found)
    _tb_bm_m = (
        float(info.get_basement_elevations().get("bottom_slab_m", 0.0) or 0.0)
        if (has_bm_rb and hasattr(info, "get_basement_elevations"))
        else 0.0
    )
    for c in sub_cols:
        d_c0 = int(c["rebar_diam_mm"])
        n_c0 = int(c["rebar_count"])
        len_starter = 0.35 + max(0.25, avg_H_found - 0.1) + _tb_bm_m + h_neck_m + (40.0 * d_c0 / 1000.0)
        add_bar(d_c0, n_c0 * len_starter, b_neck)
        d_st_n, s_n_1, _ = _parse_stirrup_label(c["stirrup_label"], 8, 150, 150)
        n_st_neck = math.ceil((h_neck_m + _tb_bm_m + 0.3) / max(s_n_1 / 1000.0, 0.05))
        add_bar(d_st_n, n_st_neck * _stirrup_unit_length_m(c["b_mm"], c["h_mm"], 30, d_st_n), b_neck)

    uniq_sub_reb = sorted({f"{c['rebar_count']}Ø{c['rebar_diam_mm']}" for c in sub_cols})
    if has_bm_rb:
        _rb_col_nm = f"Cốt thép Cột {sub_col_lbl} & Thép chờ móng ({len(sub_cols)} cột CH: {', '.join(uniq_sub_reb)})"
        _rb_col_nt = f"Cộng riêng từng cột {sub_col_lbl} (CH-...: chân vịt + ngàm móng + bản đáy {_tb_bm_m:.2f}m + H_hầm {h_neck_m:.2f}m + chờ nối 40d) + đai"
    else:
        _rb_col_nm = f"Cốt thép Cổ cột & Thép chờ móng ({len(sub_cols)} vị trí: {', '.join(uniq_sub_reb)})"
        _rb_col_nt = f"Cộng riêng từng cổ cột T1 (chân vịt + ngàm móng + cao cổ {h_neck_m:.2f}m + chờ nối 40d) + đai"
    commit_element_row(
        "Phần Móng",
        _rb_col_nm,
        b_neck,
        _rb_col_nt,
    )

    dk_res_list = getattr(results, "tie_beam_results", None) or []
    d_dk = int(settings.tie_beam_rebar_diam_mm)
    cnt_dk = int(settings.tie_beam_rebar_count)
    dk_src_tag = "mặc định"
    if dk_res_list:
        best_c, best_d = 0, 0
        for dk_it in dk_res_list:
            tl = dk_it.get("top_left") or {}
            bm = dk_it.get("bot_mid") or {}
            tr = dk_it.get("top_right") or {}
            top_c = max(int(tl.get("main_count", 2) or 2) + int(tl.get("add_count", 0) or 0), int(tr.get("main_count", 2) or 2) + int(tr.get("add_count", 0) or 0))
            bot_c = int(bm.get("main_count", 2) or 2) + int(bm.get("add_count", 0) or 0)
            tot_c = max(4, top_c + bot_c)
            d_max = max(
                int(tl.get("main_diam_mm", 0) or 0),
                int(tl.get("add_diam_mm", 0) or 0),
                int(bm.get("main_diam_mm", 0) or 0),
                int(bm.get("add_diam_mm", 0) or 0),
                int(tr.get("main_diam_mm", 0) or 0),
                int(tr.get("add_diam_mm", 0) or 0),
            )
            if d_max >= 12 and tot_c * (d_max ** 2) > best_c * (best_d ** 2):
                best_c, best_d = tot_c, d_max
        if best_d >= 12:
            cnt_dk, d_dk = best_c, best_d
            dk_src_tag = "Bước 4 FEM"

    sub_boq = get_substructure_boq_details(info, t1_cols)
    if sub_boq.get("has_v2"):
        _pl_lbl_rb = "Dầm nắp hầm / Đà kiềng" if has_bm_rb else "Đà kiềng"
        for _g_key, _g_lbl in (("tie", "Giằng móng"), ("plinth", _pl_lbl_rb)):
            _gd = sub_boq[_g_key]
            if _gd["count"] > 0 and _gd["center_len_m"] > 0:
                _b_sub: Dict[int, float] = {}
                for _seg in _gd["segments"]:
                    _L_s = float(_seg["center_len_m"])
                    add_bar(d_dk, cnt_dk * _L_s * _lap_multiplier(d_dk, True), _b_sub)
                    _n_st = math.ceil(_L_s / 0.15)
                    add_bar(8, _n_st * _stirrup_unit_length_m(int(_seg["b_mm"]), int(_seg["h_mm"]), 30, 8), _b_sub)
                commit_element_row(
                    "Phần Móng",
                    f"Cốt thép {_g_lbl} ({_gd['count']} đoạn: {cnt_dk}Ø{d_dk} + đai Ø8a150)",
                    _b_sub,
                    f"Đồng bộ Tab Phần ngầm • L={_gd['center_len_m']:.1f}m (nguồn {dk_src_tag}; có nối chồng 40d)",
                )
    else:
        tie_info = get_tie_beam_lengths(info, t1_cols)
        L_dk = tie_info["center_len_m"] if bool(getattr(info.soil, "tie_beam_enabled", True)) else 0.0
        if L_dk > 0:
            b_dk: Dict[int, float] = {}
            add_bar(d_dk, cnt_dk * L_dk * _lap_multiplier(d_dk, True), b_dk)
            n_st_dk = math.ceil(L_dk / 0.15)
            add_bar(
                8,
                n_st_dk * _stirrup_unit_length_m(settings.tie_beam_b_mm, settings.tie_beam_h_mm, 30, 8),
                b_dk,
            )
            commit_element_row(
                "Phần Móng",
                f"Cốt thép Giằng móng / Đà kiềng ({cnt_dk}Ø{d_dk} + đai Ø8a150)",
                b_dk,
                f"Tổng chiều dài L={L_dk:.1f}m ({tie_info['mode_note']}; nguồn {dk_src_tag}; có nối chồng 40d)",
            )

    gslab_boq = get_ground_slab_boq_details(info)
    if gslab_boq.get("has_ground_slab") and gslab_boq.get("has_concrete"):
        b_s1: Dict[int, float] = {}
        area_s1 = float(gslab_boq["area_m2"])
        if gslab_boq["is_structural"]:
            # Sàn BTCT chịu lực trên đà kiềng: 2 lớp Ø10a150 cả 2 phương
            len_m_per_m2 = 2.0 * (2.0 / 0.15)
            add_bar(10, area_s1 * len_m_per_m2 * _lap_multiplier(10, True), b_s1)
            s1_desc = "Cốt thép Sàn Nắp hầm / Sàn Tầng 1 chịu lực (2 lớp Ø10a150)" if has_bm_rb else "Cốt thép Sàn Tầng 1 chịu lực trên ĐK (2 lớp Ø10a150)"
        else:
            # Sàn nền BTCT cấu tạo trên nền đầm chặt: 1 lớp Ø8a200 cả 2 phương
            len_m_per_m2 = 2.0 / 0.20
            add_bar(8, area_s1 * len_m_per_m2 * _lap_multiplier(8, True), b_s1)
            s1_desc = "Cốt thép Sàn nền Tầng 1 cấu tạo (1 lớp Ø8a200)"
        commit_element_row(
            "Tầng 1 (Cốt ±0.00)",
            s1_desc,
            b_s1,
            f"S={area_s1:.2f}m² • {gslab_boq['system']}",
        )

    # --- 3. CỐT THÉP PHẦN THÂN THEO TỪNG TẦNG (CỘT GIẬT CẤP + DẦM DC/DD/DP + BẢN SÀN & BAN CÔNG) ---
    for s_idx, story in enumerate(info.stories):
        st_name = story.name
        slab_lvl_name = get_story_slab_level_name(info.stories, s_idx)
        cols_st = get_story_columns_detailed(info, story, s_idx, results, settings)
        beams_st = get_story_beams_detailed(info, story, s_idx, results, settings)
        slabs_st, slab_from_des = get_story_slabs_detailed(info, story, results)

        # 3.1 Cốt thép Cột tầng (cộng chi tiết từng trục cột)
        b_col: Dict[int, float] = {}
        for c in cols_st:
            d_c = int(c["rebar_diam_mm"])
            n_c = int(c["rebar_count"])
            extra_len = (35.0 if s_idx == len(info.stories) - 1 else 40.0) * (d_c / 1000.0)
            add_bar(d_c, n_c * (story.height_m + extra_len), b_col)

            d_st, s_end, s_mid = _parse_stirrup_label(c["stirrup_label"], 8, 100, 200)
            n_st_col = math.ceil((0.5 * story.height_m) / max(s_end / 1000.0, 0.05)) + math.ceil(
                (0.5 * story.height_m) / max(s_mid / 1000.0, 0.05)
            )
            add_bar(
                d_st,
                n_st_col * _stirrup_unit_length_m(c["b_mm"], c["h_mm"], MIN_CONCRETE_COVER_MM["column"], d_st),
                b_col,
            )
            if n_c >= 6:
                c_link_len = (max(80.0, min(c["b_mm"], c["h_mm"]) - 2.0 * MIN_CONCRETE_COVER_MM["column"]) + 2.0 * max(75.0, 10.0 * d_st)) / 1000.0
                add_bar(d_st, n_st_col * c_link_len, b_col)

        uniq_c_reb = sorted({f"{c['rebar_count']}Ø{c['rebar_diam_mm']}" for c in cols_st})
        commit_element_row(
            st_name,
            f"Cốt thép Cột ({len(cols_st)} cột: {', '.join(uniq_c_reb)})",
            b_col,
            f"Cộng riêng từng trục cột theo thiết kế Bước 4 (H={story.height_m}m + nối/neo + đai dày đầu cột)",
        )

        # 3.2 Cốt thép Dầm tầng (cộng chi tiết từng đoạn DC + DD + DP đang bật, bỏ dầm tắt)
        b_beam: Dict[int, float] = {}
        L_beam_tot = sum(bm["span_m"] for bm in beams_st)
        n_dc = sum(1 for bm in beams_st if bm["beam_type"] == "Dầm chính")
        n_dd = sum(1 for bm in beams_st if bm["beam_type"] == "Dầm dọc")
        n_dp = sum(1 for bm in beams_st if bm["is_secondary"])
        n_grid_segs = max(1, sum(1 for bm in beams_st if not bm["is_secondary"]))
        n_beam_lines = grid["nx_axes"] + grid["ny_axes"]
        grid_anch_share = n_beam_lines / n_grid_segs

        for bm in beams_st:
            L_seg = bm["span_m"]
            anch_mult = 1.0 if bm["is_secondary"] else grid_anch_share
            anch_top = 2.0 * 35.0 * (bm["top_main_d"] / 1000.0) * anch_mult
            anch_bot = 2.0 * 35.0 * (bm["bot_main_d"] / 1000.0) * anch_mult

            add_bar(
                bm["top_main_d"],
                bm["top_main_n"] * (L_seg * _lap_multiplier(bm["top_main_d"], True) + anch_top),
                b_beam,
            )
            add_bar(
                bm["bot_main_d"],
                bm["bot_main_n"] * (L_seg * _lap_multiplier(bm["bot_main_d"], True) + anch_bot),
                b_beam,
            )
            if bm["top_add_n"] > 0 and bm["top_add_d"] > 0:
                add_bar(bm["top_add_d"], bm["top_add_n"] * (0.55 * L_seg), b_beam)
            if bm["bot_add_n"] > 0 and bm["bot_add_d"] > 0:
                add_bar(bm["bot_add_d"], bm["bot_add_n"] * (0.70 * L_seg), b_beam)

            s_sup_m = max(bm["s_sup_mm"] / 1000.0, 0.05)
            s_mid_m = max(bm["s_mid_mm"] / 1000.0, 0.05)
            n_st_beam = math.ceil((0.5 * L_seg) / s_sup_m) + math.ceil((0.5 * L_seg) / s_mid_m)
            u_st_beam = _stirrup_unit_length_m(
                bm["b_mm"], bm["h_mm"], MIN_CONCRETE_COVER_MM["beam"], bm["stirrup_d"]
            )
            if bm["stirrup_legs"] >= 4:
                u_st_beam *= 1.65
            add_bar(bm["stirrup_d"], n_st_beam * u_st_beam, b_beam)

        for br_t in (results.beam_results or []):
            if br_t.get("story_name") != st_name:
                continue
            tor = br_t.get("torsion") or {}
            if tor.get("needs_torsion_rebar"):
                for n_sd, d_sd in _parse_bar_groups(str(tor.get("side_rebar_label") or ""), [(2, 12)]):
                    add_bar(d_sd, float(n_sd) * (float(br_t.get("span_m", 4.0) or 4.0) + 0.60), b_beam)

        commit_element_row(
            slab_lvl_name,
            f"Cốt thép Dầm sàn ({n_dc} DC + {n_dd} DD + {n_dp} DP, L={L_beam_tot:.1f}m)",
            b_beam,
            "Cộng từng đoạn dầm đang bật (thép chủ + tăng cường gối 0.55L + nhịp 0.70L + neo 35d & đai)",
        )

        # 3.3 Cốt thép Bản sàn & Ban công tầng (bỏ qua ô Trống, trừ lỗ thang & cộng GC mép 2Ø12)
        from core.boq import get_story_slab_opening_free_edges

        b_slab: Dict[int, float] = {}
        gc_edges_st = get_story_slab_opening_free_edges(info, story, s_idx) if slabs_st else []
        if slabs_st and slab_from_des:
            for p in slabs_st:
                lx, ly = float(p["lx_m"]), float(p["ly_m"])
                l1, l2 = min(lx, ly), max(lx, ly)
                area_p = max(1e-6, lx * ly)
                unsub_v = float(p.get("unsubtracted_void_m2", 0.0) or 0.0)
                net_ratio = max(0.0, (area_p - unsub_v) / area_p) if unsub_v > 1e-6 else 1.0
                d_b1, sb1_mm = _parse_mesh_label(str(p["bot_short"].get("label", "")), int(p["bot_short"].get("diam_mm", p["bot_short"].get("diameter_mm", 10))), int(p["bot_short"].get("spacing_mm", 150)))
                d_b2, sb2_mm = _parse_mesh_label(str(p["bot_long"].get("label", "")), int(p["bot_long"].get("diam_mm", p["bot_long"].get("diameter_mm", 10))), int(p["bot_long"].get("spacing_mm", 150)))
                s_b1, s_b2 = max(0.05, sb1_mm / 1000.0), max(0.05, sb2_mm / 1000.0)
                add_bar(d_b1, (l2 / s_b1) * (l1 + 0.40) * _lap_multiplier(d_b1, True) * net_ratio, b_slab)
                add_bar(d_b2, (l1 / s_b2) * (l2 + 0.40) * _lap_multiplier(d_b2, True) * net_ratio, b_slab)

                d_t1, st1_mm = _parse_mesh_label(str(p["top_short"].get("label", "")), int(p["top_short"].get("diam_mm", p["top_short"].get("diameter_mm", 10))), int(p["top_short"].get("spacing_mm", 150)))
                d_t2, st2_mm = _parse_mesh_label(str(p["top_long"].get("label", "")), int(p["top_long"].get("diam_mm", p["top_long"].get("diameter_mm", 10))), int(p["top_long"].get("spacing_mm", 150)))
                s_t1, s_t2 = max(0.05, st1_mm / 1000.0), max(0.05, st2_mm / 1000.0)
                if p.get("edge_condition") == "cong_xon":
                    add_bar(d_t1, (ly / s_t1) * (2.0 * lx + 0.30), b_slab)
                    add_bar(8, (lx / 0.20) * ly, b_slab)
                else:
                    len_hat_1 = 2.0 * (0.25 * l1 + 0.25)
                    len_hat_2 = 2.0 * (0.25 * l1 + 0.25)
                    add_bar(d_t1, (l2 / s_t1) * len_hat_1 * net_ratio, b_slab)
                    add_bar(d_t2, (l1 / s_t2) * len_hat_2 * net_ratio, b_slab)
                    add_bar(8, 0.35 * (area_p * net_ratio / 0.20), b_slab)
            for fe in gc_edges_st:
                add_bar(12, 2.0 * (float(fe["length_m"]) + 0.96), b_slab)
            gc_txt = f" + GC mép lỗ thang 2Ø12 ({len(gc_edges_st)} cạnh)" if gc_edges_st else ""
            slab_note = f"Bóc chi tiết từ {len(slabs_st)} ô sàn/BC Bước 4 (đã trừ lỗ thang; 2 lớp dưới + mũ gối 0.25L + CT{gc_txt})"
        elif slabs_st:
            for p in slabs_st:
                lx, ly = float(p["lx_m"]), float(p["ly_m"])
                unsub_v = float(p.get("unsubtracted_void_m2", 0.0) or 0.0)
                area_p = max(0.0, lx * ly - unsub_v)
                if p.get("edge_condition") == "cong_xon":
                    add_bar(10, (ly / 0.15) * (2.0 * lx + 0.30), b_slab)
                    add_bar(10, (ly / 0.20) * (lx + 0.30), b_slab)
                    add_bar(8, (lx / 0.20) * ly * 2.0, b_slab)
                else:
                    add_bar(10, 2.0 * (area_p / 0.15) * 1.10, b_slab)
                    add_bar(10, 1.0 * (area_p / 0.15) * 1.05, b_slab)
                    add_bar(8, 0.35 * (area_p / 0.20), b_slab)
            for fe in gc_edges_st:
                add_bar(12, 2.0 * (float(fe["length_m"]) + 0.96), b_slab)
            gc_txt = f" + GC mép lỗ thang 2Ø12 ({len(gc_edges_st)} cạnh)" if gc_edges_st else ""
            slab_note = f"Ước tính từ {len(slabs_st)} ô sàn/BC mặt bằng Tab 1 (đã trừ ô Trống & lỗ thang; Ø10a150 dưới + mũ 50%{gc_txt})"
        else:
            slab_note = "Tầng không có ô sàn bật (100% ô Trống)"

        commit_element_row(slab_lvl_name, "Cốt thép Bản sàn & Ban công BTCT", b_slab, slab_note)

    # --- 4. CỐT THÉP CẦU THANG & CẤU KIỆN PHỤ (đọc đúng kết quả thiết kế Bước 4) ---
    sw_cfg = getattr(info, "stairwell", None)
    n_stair_stories = (
        max(1, int(sw_cfg.end_story_index) - int(sw_cfg.start_story_index) + 1)
        if (sw_cfg is not None and sw_cfg.enabled)
        else max(1, info.num_stories - 1)
    )
    if results.stair_results:
        st_r = results.stair_results[0]
        st_code = str(st_r.get("stair_type_code", "2_ve_chu_U"))
        n_fl = max(1, int(st_r.get("num_flights", 2) or 2))
        n_land = max(0, int(st_r.get("num_landings", 1) if st_r.get("num_landings") is not None else 1))
        has_dcn = bool(st_r.get("has_landing_beam", True)) and n_land > 0
        b_st: Dict[int, float] = {}
        slope_rad = math.radians(float(st_r["slope_deg"]))
        len_inc = float(st_r["flight_run_m"]) / max(math.cos(slope_rad), 0.5)
        w_fl = float(st_r["flight_width_m"])
        w_land = float(st_r["landing_width_m"])
        total_run_len = n_fl * (len_inc + (w_land if n_land > 0 else 0.0) + 0.50)

        db, sb_mm = _parse_mesh_label(str(st_r.get("main_bot_label", "")), int(st_r.get("main_bot_diam_mm", 10)), int(st_r.get("main_bot_spacing_mm", 150)))
        dt, st_mm = _parse_mesh_label(str(st_r.get("top_sup_label", "")), int(st_r.get("top_sup_diam_mm", 10)), int(st_r.get("top_sup_spacing_mm", 150)))
        sb, sp_t = max(0.05, sb_mm / 1000.0), max(0.05, st_mm / 1000.0)
        d_dist, s_dist_mm = _parse_mesh_label(st_r.get("dist_rebar_label", "Ø8a200"), 8, 200)
        s_dist = max(s_dist_mm / 1000.0, 0.10)

        add_bar(db, n_stair_stories * (w_fl / sb) * total_run_len, b_st)
        top_mult = 1.25 if st_code == "ban_gap_khuc" else 0.55
        add_bar(dt, n_stair_stories * (w_fl / sp_t) * (top_mult * total_run_len), b_st)
        add_bar(d_dist, n_stair_stories * (total_run_len / s_dist) * (w_fl * 1.5), b_st)

        # Dầm chiếu nghỉ (khớp đúng khóa landing_beam_top / landing_beam_bot từ StairDesignResult)
        well_w = float(st_r.get("well_width_m", 2.0 * w_fl + 0.2))
        dcn_h_mm = int(st_r.get("landing_beam_h_mm", 300))
        if has_dcn:
            dcn_lbl = " ".join(
                str(st_r.get(k, "") or "")
                for k in ("landing_beam_top", "landing_beam_bot", "landing_beam_rebar", "landing_beam_bot_rebar", "landing_beam_top_rebar")
            )
            dcn_bars = _parse_bar_groups(dcn_lbl, [(4, 16)])
            n_dcn_tot = n_stair_stories * n_land
            for n_b, d_b in dcn_bars:
                add_bar(d_b, n_dcn_tot * float(n_b) * (well_w + 0.6), b_st)
            d_dcn_st, s_dcn_1, _ = _parse_stirrup_label(str(st_r.get("landing_beam_stirrup", "") or dcn_lbl), 8, 150, 150)
            add_bar(
                d_dcn_st,
                n_dcn_tot * math.ceil(well_w / max(s_dcn_1 / 1000.0, 0.05)) * _stirrup_unit_length_m(200, dcn_h_mm, 25, d_dcn_st),
                b_st,
            )

        commit_element_row(
            "Cầu thang & Phụ",
            f"Cốt thép Cầu thang bộ + DCN 200×{dcn_h_mm} ({n_stair_stories} tầng thang)",
            b_st,
            f"Bản thang dưới Ø{db}a{int(sb * 1000)}, mũ Ø{dt}a{int(sp_t * 1000)}, phân bố Ø{d_dist}a{s_dist_mm} + DCN",
        )

    for aux in results.aux_results:
        if aux.get("kind") == "tank":
            b_tk: Dict[int, float] = {}
            L_i, B_i, H_i = aux["inner_L_m"], aux["inner_B_m"], aux["inner_H_m"]
            area_walls = 2.0 * (L_i + B_i) * H_i
            area_plan = L_i * B_i
            dw, sw = _parse_mesh_label(aux.get("wall_rebar_label", "Ø10a150"))
            db_t, sb_t = _parse_mesh_label(aux.get("bottom_rebar_label", aux.get("wall_rebar_label", "Ø10a150")), dw, sw)
            dt_t, st_t = _parse_mesh_label(aux.get("top_rebar_label", aux.get("wall_rebar_label", "Ø10a150")), dw, sw)
            add_bar(dw, 4.0 * (area_walls / max(sw / 1000.0, 0.05)) * 1.15, b_tk)
            add_bar(db_t, 4.0 * (area_plan / max(sb_t / 1000.0, 0.05)) * 1.15, b_tk)
            add_bar(dt_t, 4.0 * (area_plan / max(st_t / 1000.0, 0.05)) * 1.15, b_tk)
            commit_element_row(
                "Phần Móng",
                f"Cốt thép {aux['tank_type']} (Thành Ø{dw}a{sw} | Đáy Ø{db_t}a{sb_t} | Nắp Ø{dt_t}a{st_t})",
                b_tk,
                f"Diện tích thành {area_walls:.1f} + đáy {area_plan:.1f} + nắp {area_plan:.1f} m² (2 lớp 2 phương)",
            )
        elif aux.get("kind") == "lintel":
            b_lin: Dict[int, float] = {}
            n_lin_tot = settings.num_lintels_per_floor * max(1, info.num_stories - 1)
            l_full = float(aux["clear_span_m"]) + (0.50 if float(aux["clear_span_m"]) >= 2.0 else 0.40)
            bot_bars = _parse_bar_groups(str(aux.get("bot_rebar", "")), [(2, 12)])
            top_bars = _parse_bar_groups(str(aux.get("top_rebar", "")), [(2, 12)])
            for n_b, d_b in bot_bars + top_bars:
                add_bar(d_b, n_lin_tot * float(n_b) * l_full, b_lin)
            d_l_st, s_l_1, _ = _parse_stirrup_label(str(aux.get("stirrup", "")), 6, 150, 150)
            add_bar(
                d_l_st,
                n_lin_tot * math.ceil(l_full / max(s_l_1 / 1000.0, 0.05)) * _stirrup_unit_length_m(aux["b_mm"], aux["h_mm"], 20, d_l_st),
                b_lin,
            )
            commit_element_row(
                "Cầu thang & Phụ",
                f"Cốt thép Lanh tô cửa ({n_lin_tot} cấu kiện {aux['b_mm']}×{aux['h_mm']})",
                b_lin,
                f"{n_lin_tot} cái × L={l_full:.2f}m (Dưới {aux.get('bot_rebar', '2Ø12')}, Trên {aux.get('top_rebar', '2Ø12')}, Đai {aux.get('stirrup', 'Ø6a150')})",
            )
        elif aux.get("kind") == "elevator":
            b_ev: Dict[int, float] = {}
            w_e = float(aux.get("shaft_w_m", 1.6) or 1.6)
            l_e = float(aux.get("shaft_l_m", 1.6) or 1.6)
            pit_d = float(aux.get("pit_depth_m", 1.4) or 1.4)
            h_sh = float(aux.get("total_shaft_height_m", 10.0) or 10.0)
            pw_e = float(aux.get("pit_wall_mm", 200) or 200) / 1000.0
            perim_e = 2.0 * (w_e + l_e + 2.0 * pw_e)
            dw_p, sw_p = _parse_mesh_label(str(aux.get("pit_wall_rebar_label", "Ø10a150")), 10, 150)
            db_p, sb_p = _parse_mesh_label(str(aux.get("pit_slab_rebar_label", "Ø12a150")), 12, 150)
            sw_pm = max(sw_p / 1000.0, 0.05)
            sb_pm = max(sb_p / 1000.0, 0.05)
            add_bar(dw_p, 2.0 * (perim_e / sw_pm) * (pit_d + 0.85) + 2.0 * (pit_d / sw_pm) * (perim_e + 1.60), b_ev)
            add_bar(db_p, 4.0 * ((w_e + 2.0 * pw_e) * (l_e + 2.0 * pw_e) / sb_pm) * 1.12, b_ev)
            if aux.get("shaft_type") == "vach_btct":
                dv_s, sv_s = _parse_mesh_label(str(aux.get("shaft_wall_rebar_v", "Ø10a150")), 10, 150)
                sv_sm = max(sv_s / 1000.0, 0.05)
                # Thép đứng 2 lớp (trừ 20% mặt cửa, có nối chồng 40d) + thép ngang 2 lớp (có móc neo góc)
                l_sh_v = 2.0 * ((perim_e * 0.80) / sv_sm) * (h_sh + 0.40) * _lap_multiplier(dv_s, False)
                l_sh_h = (h_sh / sv_sm) * (2.4 * (w_e + 0.46) + 4.0 * (l_e + 0.46))
                add_bar(dv_s, l_sh_v + l_sh_h, b_ev)
            else:
                col_bars = _parse_bar_groups(str(aux.get("shaft_col_rebar", "4Ø16")), [(4, 16)])
                for n_b, d_b in col_bars:
                    add_bar(d_b, 4.0 * float(n_b) * (h_sh + 1.0), b_ev)
                col_sz = int(aux.get("col_size_mm", 200) or 200)
                add_bar(8, 4.0 * math.ceil(h_sh / 0.15) * _stirrup_unit_length_m(col_sz, col_sz, 25, 8), b_ev)
                n_ties = int(aux.get("shaft_tie_beam_levels", 6) or 6)
                add_bar(14, n_ties * 4.0 * perim_e * 1.10, b_ev)
                add_bar(8, n_ties * math.ceil(perim_e / 0.15) * _stirrup_unit_length_m(col_sz, 200, 25, 8), b_ev)
            oh_span = float(aux.get("overhead_beam_span_m", 1.8) or 1.8) + 0.4
            oh_bars = _parse_bar_groups(str(aux.get("overhead_beam_top", "")) + " " + str(aux.get("overhead_beam_bot", "")), [(4, 16)])
            for n_b, d_b in oh_bars:
                add_bar(d_b, 2.0 * float(n_b) * (oh_span + 0.5), b_ev)
            d_oh_st, s_oh_st, _ = _parse_stirrup_label(str(aux.get("overhead_beam_stirrup", "Ø8a150")), 8, 150, 150)
            add_bar(d_oh_st, 2.0 * math.ceil(oh_span / max(s_oh_st / 1000.0, 0.05)) * _stirrup_unit_length_m(200, 350, 25, d_oh_st), b_ev)
            commit_element_row(
                "Cầu thang & Phụ",
                f"Cốt thép Thang máy {aux['capacity_kg']}kg (Hố pit + Giếng thang + Dầm đỉnh)",
                b_ev,
                f"Hố pit (Vách {aux['pit_wall_rebar_label']}, Đáy {aux['pit_slab_rebar_label']}) + {aux['shaft_type_label']} + Dầm đỉnh {aux['overhead_beam_size']}",
            )
        elif aux.get("kind") == "basement":
            b_bm: Dict[int, float] = {}
            w_b = float(aux.get("plan_W_m", info.grid.total_width_m) or info.grid.total_width_m)
            l_b = float(aux.get("plan_L_m", info.grid.total_length_m) or info.grid.total_length_m)
            ch_b = float(aux.get("clear_height_m", 2.4) or 2.4)
            tw_b = float(aux.get("wall_thick_mm", 250) or 250) / 1000.0
            tb_b = float(aux.get("bottom_slab_mm", 300) or 300) / 1000.0
            # Mép ngoài vách & bản đáy nằm gọn đúng biên lưới trục W × L (Đợt 37C)
            perim_b = max(4.0, 2.0 * ((w_b - tw_b) + (l_b - tw_b)))
            area_wall_b = perim_b * ch_b
            area_slab_b = w_b * l_b
            dw_o, sw_o = _parse_mesh_label(str(aux.get("wall_rebar_v_outer", "Ø12a150")), 12, 150)
            dw_i, sw_i = _parse_mesh_label(str(aux.get("wall_rebar_v_inner", "Ø12a150")), 12, 150)
            dh_w, sh_w = _parse_mesh_label(str(aux.get("wall_rebar_h", "Ø10a180")), 10, 180)
            ds_b, ss_b = _parse_mesh_label(str(aux.get("slab_rebar_label", "Ø12a150")), 12, 150)
            # Vách đứng mặt ngoài + mặt trong (kể ngàm bản đáy tb_b + móc neo 2 đầu đồng bộ BBS)
            add_bar(dw_o, (perim_b / max(sw_o / 1000.0, 0.05)) * (ch_b + tb_b + 0.70), b_bm)
            add_bar(dw_i, (perim_b / max(sw_i / 1000.0, 0.05)) * (ch_b + tb_b + 0.60), b_bm)
            # Thép ngang vách 2 lớp (trừ lớp bảo vệ 2×40mm + móc neo 2×250mm + nối chồng 40d, đồng bộ BBS)
            l_bm_h = 2.0 * (ch_b / max(sh_w / 1000.0, 0.05)) * (2.0 * (max(1.0, w_b - 0.08) + 0.50) + 2.0 * (max(1.0, l_b - 0.08) + 0.50)) * _lap_multiplier(dh_w, True)
            add_bar(dh_w, l_bm_h, b_bm)
            # Bản đáy nằm gọn W × L, 2 phương 2 lớp (trừ lớp bảo vệ 2×40mm + móc biên 2×220mm + nối chồng 40d)
            ss_bm = max(ss_b / 1000.0, 0.05)
            l_bm_s = (
                2.0 * (l_b / ss_bm) * (max(1.0, w_b - 0.08) + 0.44)
                + 2.0 * (w_b / ss_bm) * (max(1.0, l_b - 0.08) + 0.44)
            ) * _lap_multiplier(ds_b, True)
            add_bar(ds_b, l_bm_s, b_bm)
            if aux.get("has_ramp"):
                r_area = float(aux.get("ramp_length_m", 5.5) or 5.5) * float(aux.get("ramp_width_m", 2.8) or 2.8)
                dr_b, sr_b = _parse_mesh_label(str(aux.get("ramp_rebar_label", "Ø12a150")), 12, 150)
                add_bar(dr_b, 4.0 * (r_area / max(sr_b / 1000.0, 0.05)) * 1.12, b_bm)
            commit_element_row(
                "Phần Móng",
                f"Cốt thép {aux['mode_label']} (Vách {aux['wall_rebar_v_outer']} | Đáy {aux['slab_rebar_label']})",
                b_bm,
                f"Vách {area_wall_b:.1f} m² (ngoài/trong + ngang {aux['wall_rebar_h']}) + Bản đáy {area_slab_b:.1f} m² (2 lớp 2 phương)",
            )
        elif aux.get("kind") == "transfer_beam":
            b_pc: Dict[int, float] = {}
            h_pc_m = float(aux.get("total_col_height_m", 6.8) or 6.8)
            cb_pc = int(aux.get("col_b_mm", 200) or 200)
            ch_pc = int(aux.get("col_h_mm", 300) or 300)
            bm_b_pc = int(aux.get("beam_b_mm", 250) or 250)
            bm_h_pc = int(aux.get("beam_h_mm", 500) or 500)
            for n_b, d_b in _parse_bar_groups(str(aux.get("col_rebar_label", "4Ø16")), [(4, 16)]):
                add_bar(d_b, float(n_b) * (h_pc_m + 0.65) * _lap_multiplier(d_b, False), b_pc)
            add_bar(8, (math.ceil(h_pc_m / 0.15) + 2) * _stirrup_unit_length_m(cb_pc, ch_pc, 25, 8), b_pc)
            d_hg = int(aux.get("hanger_stirrup_diam_mm", 10) or 10)
            legs_hg = int(aux.get("hanger_stirrup_legs", 2) or 2)
            n_hg = int(aux.get("hanger_stirrup_count", 8) or 8)
            u_hg = _stirrup_unit_length_m(bm_b_pc, bm_h_pc, 25, d_hg) + (
                max(0, legs_hg - 2) * (max(150, bm_h_pc - 50) + 180) / 1000.0
            )
            add_bar(d_hg, float(n_hg) * u_hg, b_pc)
            if aux.get("needs_bentup_bars") and int(aux.get("bentup_bar_count", 0) or 0) > 0:
                nb_v = int(aux["bentup_bar_count"])
                db_v = int(aux.get("bentup_bar_diam_mm", 16) or 16)
                l_v_m = (ch_pc + 2 * bm_h_pc + 800) / 1000.0
                add_bar(db_v, float(nb_v) * l_v_m, b_pc)
            commit_element_row(
                "Cầu thang & Phụ",
                f"Cốt thép Cột cấy {aux['col_id']} + Cốt treo/Vai bò trên {aux['transfer_beam_label']}",
                b_pc,
                f"Cột {aux['col_rebar_label']} (H={h_pc_m}m) + Treo {aux['hanger_stirrup_label']} + {aux['bentup_bar_label']}",
            )

    # Tổng hợp khối lượng theo từng đường kính (đã cộng hao hụt tương ứng)
    rebar_by_diameter_gross: Dict[str, float] = {}
    for d in sorted(by_diam_net.keys()):
        w_pct = _waste_for_diam(d, settings)
        _, gross_kg = apply_waste(by_diam_net[d], w_pct)
        rebar_by_diameter_gross[f"Ø{d}"] = round(gross_kg, 1)

    return items, rebar_by_diameter_gross
