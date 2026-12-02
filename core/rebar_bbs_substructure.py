"""Sinh bảng thống kê cốt thép (BBS) phần ngầm: Móng, Thép chờ cổ cột & Hệ Đà kiềng / Giằng móng."""

from __future__ import annotations

import logging
import math
import re
from core.design.foundation_design import ensure_pile_cap_cage_fields
from core.design.rebar_user_check import parse_mesh_label, parse_stirrup_label
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from typing import List
from typing import Any, Callable, Dict, Optional, Tuple


def _with_lap_40d(length_mm: int, d_mm: int) -> int:
    """Cộng chiều dài nối chồng 40d khi chiều dài thanh vượt cây thương mại 11.7m."""
    if length_mm <= 11700:
        return length_mm
    n_laps = int((length_mm - 1) // 11700)
    return length_mm + n_laps * 40 * max(10, int(d_mm))


def _extract_n_diam(text: str, default_n: int = 3, default_d: int = 16) -> Tuple[int, int]:
    """Đọc nhanh mẫu dạng '3Ø18' hoặc '4d16' từ chuỗi ghi chú."""
    m = re.search(r"(\d+)\s*[ØøΦdD]\s*(\d+)", str(text or ""))
    if m:
        return max(1, int(m.group(1))), int(m.group(2))
    return default_n, default_d


def _is_top_story(info: ProjectInfo, story_name: str) -> bool:
    return bool(info.stories) and (story_name == "Tầng Mái" or info.stories[-1].name == story_name)


def _story_height_mm(info: ProjectInfo, story_name: str) -> int:
    for s in info.stories:
        if s.name == story_name:
            return int(round(float(s.height_m) * 1000))
    return 3400


def _append_substructure_bbs_items(
    info: ProjectInfo,
    results: ProjectResults,
    _add: Callable[..., None],
    ground_col_map: Dict[str, Tuple[int, int, str]],
    ground_story: str,
    g_main: str,
    g_slab: str,
    g_stir: str,
    tie_beam_b_mm: int,
    tie_beam_h_mm: int,
    tie_beam_d_mm: int,
    logger: logging.Logger,
) -> None:
    """Sinh các số hiệu thép cho Phần 1 (Móng + thép chờ cổ cột) và Phần 2 (Đà kiềng / Giằng móng)."""
    # ==========================================================================
    # 1. MÓNG (ĐƠN / BĂNG / ĐÀI CỌC) + THÉP CHỜ CỔ CỘT
    # ==========================================================================
    for r in results.foundation_results:
        fid = str(r.get("foundation_id", "M1"))
        ftype = str(r.get("foundation_type", info.soil.foundation_type))
        ax_id = str(r.get("axis_id", ""))
        src = str(r.get("rebar_source", "🤖 Mặc định"))
        L_mm = max(600, int(round(float(r.get("L_m", 1.4) or 1.4) * 1000)))
        B_mm = max(600, int(round(float(r.get("B_m", 1.2) or 1.2) * 1000)))
        H_mm = max(350, int(round(float(r.get("H_m", 0.5) or 0.5) * 1000)))

        dx, sx = parse_mesh_label(r.get("rebar_x_label", ""), 12, 150)
        dy, sy = parse_mesh_label(r.get("rebar_y_label", ""), 12, 150)
        hook_h = max(150, min(300, H_mm - 120))

        # Lớp đáy phương X (dọc cạnh L)
        nx_bars = int(math.ceil(max(200, B_mm - 100) / max(80, sx))) + 1
        _add(
            "Móng",
            f"{fid} ({ax_id})",
            f"Thép đáy phương X ({r.get('rebar_x_label', f'Ø{dx}a{sx}')})",
            dx,
            "U_HOOK_2",
            {"a": max(300, L_mm - 100), "b": hook_h, "c": hook_h},
            nx_bars,
            1,
            src,
            g_main,
        )

        # Lớp đáy phương Y (dọc cạnh B)
        ny_bars = int(math.ceil(max(200, L_mm - 100) / max(80, sy))) + 1
        _add(
            "Móng",
            f"{fid} ({ax_id})",
            f"Thép đáy phương Y ({r.get('rebar_y_label', f'Ø{dy}a{sy}')})",
            dy,
            "U_HOOK_2",
            {"a": max(300, B_mm - 100), "b": hook_h, "c": hook_h},
            ny_bars,
            1,
            src,
            g_main,
        )

        if ftype == "Móng băng":
            # Thép dọc trên (nhịp) + dưới (gối cột) & đai theo đúng kích thước dầm móng băng beam_b × beam_h
            bm_b_mb = int(r.get("beam_b_mm", 300) or 300)
            bm_h_mb = int(r.get("beam_h_mm", 600) or 600)
            mb_hook = max(250, bm_h_mb - 100)
            extra_txt = str(r.get("extra_beam_rebar", "") or "")
            raw_grps = re.findall(r"(\d+)\s*[ØøΦdD]\s*(\d+)(?!\s*a\d)", extra_txt)
            mb_groups = [(int(n), int(d)) for n, d in raw_grps if int(n) > 0]
            if not mb_groups:
                mb_groups = [(3, 18), (3, 18)]
            elif len(mb_groups) == 1:
                mb_groups = [mb_groups[0], mb_groups[0]]
            for g_idx, (n_g, d_g) in enumerate(mb_groups):
                pos_g = "Thép dọc trên (nhịp)" if g_idx == 0 else "Thép dọc dưới (gối cột)"
                _add(
                    "Móng",
                    f"{fid} ({ax_id})",
                    f"{pos_g} Dầm móng băng ({n_g}Ø{d_g})",
                    d_g,
                    "U_HOOK_2",
                    {"a": max(500, L_mm - 100), "b": mb_hook, "c": mb_hook},
                    n_g,
                    1,
                    src,
                    g_main,
                )
            sd_bm, s_bm, _ = parse_stirrup_label(extra_txt, 8, 150, 150)
            n_st_bm = int(math.ceil(L_mm / max(100, s_bm))) + 1
            _add(
                "Móng",
                f"{fid} ({ax_id})",
                f"Thép đai Dầm móng băng {bm_b_mb}×{bm_h_mb} (Ø{sd_bm}a{s_bm})",
                sd_bm,
                "STIRRUP_135",
                {"a": max(150, bm_b_mb - 80), "b": max(250, bm_h_mb - 80)},
                n_st_bm,
                1,
                src,
                g_stir,
            )
        else:
            # Nếu là Móng cọc ép -> Bóc đầy đủ RỌ THÉP ĐÀI CỌC (Lưới trên, Đai hông, Râu đầu cọc, Chân chó)
            if ftype == "Móng cọc ép":
                ensure_pile_cap_cage_fields(r)
                dtx, stx = parse_mesh_label(r.get("top_rebar_x_label", ""), 10, 200)
                dty, sty = parse_mesh_label(r.get("top_rebar_y_label", ""), 10, 200)
                nx_top = int(math.ceil(max(200, B_mm - 100) / max(80, stx))) + 1
                ny_top = int(math.ceil(max(200, L_mm - 100) / max(80, sty))) + 1
                _add(
                    "Móng",
                    f"{fid} ({ax_id})",
                    f"Rọ thép lớp trên phương X ({r.get('top_rebar_x_label', f'Ø{dtx}a{stx}')})",
                    dtx,
                    "U_TOP_CAP",
                    {"a": max(300, L_mm - 100), "b": hook_h, "c": hook_h},
                    nx_top,
                    1,
                    src,
                    g_slab if dtx <= 10 else g_main,
                )
                _add(
                    "Móng",
                    f"{fid} ({ax_id})",
                    f"Rọ thép lớp trên phương Y ({r.get('top_rebar_y_label', f'Ø{dty}a{sty}')})",
                    dty,
                    "U_TOP_CAP",
                    {"a": max(300, B_mm - 100), "b": hook_h, "c": hook_h},
                    ny_top,
                    1,
                    src,
                    g_slab if dty <= 10 else g_main,
                )
                sh_d = int(r.get("side_hoop_diam_mm", 10) or 10)
                sh_layers = int(r.get("side_hoop_layers", 2) or 2)
                if sh_layers > 0:
                    _add(
                        "Móng",
                        f"{fid} ({ax_id})",
                        f"Đai vòng mặt bên / đai hông rọ đài ({r.get('side_hoop_label', f'{sh_layers} lớp Ø{sh_d}')})",
                        sh_d,
                        "STIRRUP_135",
                        {"a": max(300, L_mm - 100), "b": max(300, B_mm - 100)},
                        sh_layers,
                        1,
                        src,
                        g_slab if sh_d <= 10 else g_main,
                    )
                n_piles = max(1, int(r.get("pile_count", 2) or 2))
                pd_d = int(r.get("pile_dowel_diam_mm", 16) or 16)
                pd_cnt = int(r.get("pile_dowel_count_per_pile", 4) or 4)
                pd_lan = int(r.get("pile_dowel_anchor_mm", 560) or 560)
                _add(
                    "Móng",
                    f"{fid} ({ax_id})",
                    f"Thép râu đầu cọc bẻ loe ngàm đài ({n_piles} cọc × {pd_cnt}Ø{pd_d})",
                    pd_d,
                    "L_HOOK_1",
                    {"a": max(400, pd_lan), "b": max(200, int(round(pd_lan * 0.4)))},
                    n_piles * pd_cnt,
                    1,
                    src,
                    g_main,
                )
                ch_d = int(r.get("chair_bar_diam_mm", 12) or 12)
                ch_cnt = int(r.get("chair_bar_count", 4) or 4)
                _add(
                    "Móng",
                    f"{fid} ({ax_id})",
                    f"Chân chó kê lưới thép lớp trên ({ch_cnt} cái Ø{ch_d})",
                    ch_d,
                    "U_TOP_CAP",
                    {"a": 250, "b": max(200, H_mm - 180), "c": max(200, H_mm - 180)},
                    ch_cnt,
                    1,
                    src,
                    g_main,
                )

            # Thép dọc Cột Tầng hầm (CH-...) HOẶC Thép chờ cổ cột cắm vào đế móng / đài cọc
            _bm_bbs = getattr(info, "basement", None)
            _has_bm_bbs = bool(_bm_bbs is not None and getattr(_bm_bbs, "enabled", False))
            _bm_lbl_bbs = ("Bán hầm" if str(getattr(_bm_bbs, "mode", "ban_ham") or "ban_ham") == "ban_ham" else "Tầng hầm") if _has_bm_bbs else "Cổ cột"
            c_cnt, c_d, c_src = ground_col_map.get(ax_id, (4, 16, src))
            _nk_match = None
            for _nk_r in getattr(results, "neck_column_results", None) or []:
                if str(_nk_r.get("axis_label", "")) == str(ax_id):
                    _nk_match = _nk_r
                    _nk_cnt = int(_nk_r.get("rebar_count", 0) or 0)
                    _nk_d = int(_nk_r.get("rebar_diam_mm", 0) or 0)
                    if _nk_cnt * (_nk_d ** 2) >= c_cnt * (c_d ** 2) and _nk_cnt >= 4 and _nk_d >= 12:
                        c_cnt, c_d, c_src = _nk_cnt, _nk_d, "🤖 Mặc định"
                    break
            _h_raw = (r.get("H_m") or r.get("H_cap_m") or 0.5) if isinstance(r, dict) else 0.5
            h_embed_mm = max(350, int(round(float(_h_raw) * 1000)) - 100)
            if _has_bm_bbs:
                _el_bbs = info.get_basement_elevations() if hasattr(info, "get_basement_elevations") else {}
                _ch_mm = int(round(float(_el_bbs.get("clear_height_m", 2.40) or 2.40) * 1000))
                _tb_mm = int(round(float(_el_bbs.get("bottom_slab_m", 0.30) or 0.30) * 1000))
                vert_mm = max(1800, h_embed_mm + _tb_mm + _ch_mm + 40 * c_d)
                bend_mm = max(250, 20 * c_d)
                _cb_ch, _ch_ch = (
                    info.get_basement_column_section_mm(ax_id)
                    if hasattr(info, "get_basement_column_section_mm")
                    else (250, 300)
                )
                if _nk_match is not None and int(_nk_match.get("b_mm", 0) or 0) > 0:
                    _cb_ch = int(_nk_match["b_mm"])
                    _ch_ch = int(_nk_match["h_mm"])
                _add(
                    "Móng",
                    f"Cột {_bm_lbl_bbs} CH-{ax_id} ({_cb_ch}×{_ch_ch})",
                    f"Thép dọc Cột {_bm_lbl_bbs} & chờ móng ({c_cnt}Ø{c_d}, H={_ch_mm}mm + nối 40d)",
                    c_d,
                    "L_HOOK_1",
                    {"a": vert_mm, "b": bend_mm},
                    c_cnt,
                    1,
                    c_src,
                    g_main,
                )
                _st_lbl_ch = str((_nk_match or {}).get("stirrup_label", "Ø8a150") or "Ø8a150")
                _d_st_ch, _s_st_ch, _ = parse_stirrup_label(_st_lbl_ch, 8, 150, 150)
                _n_st_ch = max(6, int(math.ceil((_ch_mm + _tb_mm + 300) / max(80, _s_st_ch))) + 1)
                _add(
                    "Móng",
                    f"Cột {_bm_lbl_bbs} CH-{ax_id} ({_cb_ch}×{_ch_ch})",
                    f"Thép đai Cột {_bm_lbl_bbs} (Ø{_d_st_ch}a{_s_st_ch})",
                    _d_st_ch,
                    "STIRRUP_135",
                    {"a": max(100, _cb_ch - 60), "b": max(100, _ch_ch - 60)},
                    _n_st_ch,
                    1,
                    c_src,
                    g_stir,
                )
            else:
                df_mm = int(round(float(info.soil.foundation_depth_m or 1.5) * 1000))
                neck_cfg_m = getattr(info.soil, "foundation_neck_height_m", None)
                if neck_cfg_m is not None:
                    neck_tot_mm = int(round(max(0.0, float(neck_cfg_m)) * 1000)) + h_embed_mm
                    vert_mm = max(1000, neck_tot_mm + 40 * c_d)
                else:
                    vert_mm = max(1200, df_mm + 40 * c_d)
                bend_mm = max(250, 20 * c_d)
                _add(
                    "Móng",
                    f"{fid} ({ax_id})",
                    f"Thép chờ cổ cột ({c_cnt}Ø{c_d}, nối 40d)",
                    c_d,
                    "L_HOOK_1",
                    {"a": vert_mm, "b": bend_mm},
                    c_cnt,
                    1,
                    c_src,
                    g_main,
                )

    # Dự phòng Móng & Thép chờ Cổ cột khi đã thiết kế phần thân nhưng chưa chạy Móng Bước 4
    # (đảm bảo BBS không bị thiếu ~1.3 tấn so với BOQ phần móng và đồng bộ đúng chiều cao cổ móng)
    if (not results.foundation_results) and (results.column_results or results.beam_results or results.slab_results):
        _bm_fb = getattr(info, "basement", None)
        _has_bm_fb = bool(_bm_fb is not None and getattr(_bm_fb, "enabled", False))
        _bm_lbl_fb = ("Bán hầm" if str(getattr(_bm_fb, "mode", "ban_ham") or "ban_ham") == "ban_ham" else "Tầng hầm") if _has_bm_fb else "Cổ cột"
        if _has_bm_fb and hasattr(info, "get_basement_elevations"):
            _el_fb = info.get_basement_elevations()
            _neck_h_mm = int(round((float(_el_fb.get("clear_height_m", 2.40) or 2.40) + float(_el_fb.get("bottom_slab_m", 0.30) or 0.30)) * 1000))
        else:
            _neck_h_mm = int(round(max(0.0, float(info.soil.foundation_neck_height_m or 0.0)) * 1000))
        _n_fnd_ax = max(1, len(info.grid.x_labels) * len(info.grid.y_labels))
        _ftype_def = str(info.soil.foundation_type or "Móng đơn")
        _f_L_mm = 1600 if _ftype_def == "Móng cọc ép" else 1400
        _f_B_mm = 1600 if _ftype_def == "Móng cọc ép" else 1200
        _f_H_mm = 700 if _ftype_def == "Móng cọc ép" else 500
        _f_hook = max(150, min(300, _f_H_mm - 120))
        _f_src = "🤖 Dự phòng theo BOQ"

        # 1a. Lưới thép đáy (và lưới trên nếu Móng cọc ép)
        _nx_fb = int(math.ceil(max(200, _f_B_mm - 100) / 150)) + 1
        _ny_fb = int(math.ceil(max(200, _f_L_mm - 100) / 150)) + 1
        _add(
            "Móng",
            f"{_ftype_def} mặc định ({_n_fnd_ax} vị trí)",
            "Thép đáy phương X (Ø12a150 — dự phòng)",
            12,
            "U_HOOK_2",
            {"a": _f_L_mm - 100, "b": _f_hook, "c": _f_hook},
            _nx_fb,
            _n_fnd_ax,
            _f_src,
            g_main,
        )
        _add(
            "Móng",
            f"{_ftype_def} mặc định ({_n_fnd_ax} vị trí)",
            "Thép đáy phương Y (Ø12a150 — dự phòng)",
            12,
            "U_HOOK_2",
            {"a": _f_B_mm - 100, "b": _f_hook, "c": _f_hook},
            _ny_fb,
            _n_fnd_ax,
            _f_src,
            g_main,
        )
        if _ftype_def == "Móng cọc ép":
            _nx_top_fb = int(math.ceil(max(200, _f_B_mm - 100) / 200)) + 1
            _ny_top_fb = int(math.ceil(max(200, _f_L_mm - 100) / 200)) + 1
            _add(
                "Móng",
                f"{_ftype_def} mặc định ({_n_fnd_ax} vị trí)",
                "Rọ thép lớp trên phương X (Ø10a200 — dự phòng)",
                10,
                "U_HOOK_2",
                {"a": _f_L_mm - 100, "b": 200, "c": 200},
                _nx_top_fb,
                _n_fnd_ax,
                _f_src,
                g_slab,
            )
            _add(
                "Móng",
                f"{_ftype_def} mặc định ({_n_fnd_ax} vị trí)",
                "Rọ thép lớp trên phương Y (Ø10a200 — dự phòng)",
                10,
                "U_HOOK_2",
                {"a": _f_B_mm - 100, "b": 200, "c": 200},
                _ny_top_fb,
                _n_fnd_ax,
                _f_src,
                g_slab,
            )

        # 1b. Thép chờ & Đai Cổ cột theo đúng thiết kế cột tầng trệt (ground_col_map)
        _ground_cols = [c for c in results.column_results if c.get("story_name") == ground_story]
        for _gc in _ground_cols:
            _ax_g = str(_gc.get("axis_label", "") or _gc.get("col_id", "C1"))
            _n_c = max(4, int(_gc.get("rebar_count", 4) or 4))
            _d_c = max(14, int(_gc.get("rebar_diam_mm", 16) or 16))
            _bc = int(_gc.get("b_mm", 200) or 200)
            _hc = int(_gc.get("h_mm", 300) or 300)
            _c_src = str(_gc.get("rebar_source", _f_src))
            _v_len = max(600, _f_H_mm - 100 + _neck_h_mm + 40 * _d_c)
            if _has_bm_fb and hasattr(info, "get_basement_column_section_mm"):
                _bc, _hc = info.get_basement_column_section_mm(_ax_g)
            _el_fb_nm = f"Cột {_bm_lbl_fb} CH-{_ax_g} ({_bc}×{_hc})" if _has_bm_fb else f"Cổ cột {_ax_g} ({_bc}×{_hc})"
            _pos_fb_m = (
                f"Thép dọc Cột {_bm_lbl_fb} & chờ móng ({_n_c}Ø{_d_c}, H={_neck_h_mm}mm + nối 40d)"
                if _has_bm_fb
                else f"Thép chờ cổ cột ({_n_c}Ø{_d_c}, cổ {_neck_h_mm}mm + nối 40d)"
            )
            _add(
                "Móng",
                _el_fb_nm,
                _pos_fb_m,
                _d_c,
                "L_BEND",
                {"a": _v_len, "b": 300},
                _n_c,
                1,
                _c_src,
                g_main,
            )
            _n_st_nk = max(4, int(math.ceil((_neck_h_mm + 400) / 100)) + 1)
            _add(
                "Móng",
                _el_fb_nm,
                f"Thép đai Cột {_bm_lbl_fb} (Ø8a100)" if _has_bm_fb else "Thép đai cổ cột (Ø8a100)",
                8,
                "STIRRUP_135",
                {"a": max(100, _bc - 60), "b": max(100, _hc - 60)},
                _n_st_nk,
                1,
                _c_src,
                g_stir,
            )

    # ==========================================================================
    # 2. HỆ ĐÀ KIỀNG / GIẰNG MÓNG (ĐỒNG BỘ LƯỚI TRỤC)
    # ==========================================================================
    w_tot_mm = int(round(float(info.grid.total_width_m) * 1000))
    l_tot_mm = int(round(float(info.grid.total_length_m) * 1000))
    n_x_lines = len(info.grid.y_labels)
    n_y_lines = len(info.grid.x_labels)
    dk_hook = max(200, tie_beam_h_mm - 80)

    def _resolve_dk_rebar_for_dir(dir_code: str) -> tuple[int, int, str]:
        dk_res_list = getattr(results, "tie_beam_results", None) or []
        if not dk_res_list:
            return 4, tie_beam_d_mm, "🤖 Mặc định"
        matched = [
            x for x in dk_res_list
            if (dir_code == "X" and (str(x.get("beam_id", "")).upper().startswith("DK-X") or str(x.get("axis_label", "")) in info.grid.y_labels))
            or (dir_code == "Y" and (str(x.get("beam_id", "")).upper().startswith("DK-Y") or str(x.get("axis_label", "")) in info.grid.x_labels))
        ]
        pool = matched or dk_res_list
        best_cnt, best_d = 4, tie_beam_d_mm
        for item in pool:
            tl = item.get("top_left") or {}
            bm = item.get("bot_mid") or {}
            tr = item.get("top_right") or {}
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
            if d_max >= 12 and tot_c * (d_max ** 2) > best_cnt * (best_d ** 2):
                best_cnt, best_d = tot_c, d_max
        return best_cnt, best_d, "🤖 Mặc định"

    dk_cnt_x, dk_d_x, dk_src_x = _resolve_dk_rebar_for_dir("X")
    dk_cnt_y, dk_d_y, dk_src_y = _resolve_dk_rebar_for_dir("Y")

    # Đồng bộ trực tiếp với cấu hình Phần ngầm v2 (tách rõ Giằng móng & Đà kiềng, tự khử trùng khi H_cổ = 0)
    _used_sub_v2 = False
    try:
        from models.substructure_model import (
            get_or_sync_substructure_config,
            resolve_substructure_beams,
            sync_foundation_depth_with_neck,
        )

        _sub_cfg_bbs = get_or_sync_substructure_config(info)
        _neck_h_bbs = sync_foundation_depth_with_neck(info)
        _res_sub_bbs = resolve_substructure_beams(_sub_cfg_bbs, neck_column_height_m=_neck_h_bbs, level1_z_m=0.0)
        _has_bm_sg = bool(getattr(getattr(info, "basement", None), "enabled", False))
        _sub_groups = [
            ("Giằng móng", _res_sub_bbs.active_tie_beams),
            ("Dầm nắp hầm / Đà kiềng" if _has_bm_sg else "Đà kiềng", _res_sub_bbs.active_plinth_beams),
        ]
        if any(segs for _, segs in _sub_groups):
            _used_sub_v2 = True
            _is_strip_fnd = str(getattr(info.soil, "foundation_type", "") or "") == "Móng băng"
            _flay_bbs = getattr(info.soil, "foundation_layout", None)
            _strip_dir = str(_flay_bbs.get("strip_direction", "Y") if isinstance(_flay_bbs, dict) else "Y").upper()
            for _sub_lbl, _segs in _sub_groups:
                if not _segs:
                    continue
                # Gom các đoạn theo (phương, trục) để tạo thanh thép liên tục đúng thi công
                # Với Móng băng: không sinh trùng Đà kiềng/Giằng dọc theo phương đã có dầm móng băng
                _by_axis: Dict[Tuple[str, str], List[Any]] = {}
                for _sg in _segs:
                    _sg_dir = str(_sg.axis_dir).upper()
                    if _is_strip_fnd and (_strip_dir == _sg_dir or (_strip_dir == "Y" and _sg_dir == "Y")):
                        continue
                    _by_axis.setdefault((_sg_dir, str(_sg.axis_line)), []).append(_sg)
                # Gom tiếp các trục cùng (phương, tổng chiều dài mm, b, h) để bảng BBS gọn đẹp
                _grouped_lines: Dict[Tuple[str, int, int, int], List[str]] = {}
                for (_adir, _aline), _alist in _by_axis.items():
                    _len_mm = int(round(sum(float(x.length_m) for x in _alist) * 1000))
                    if _len_mm <= 0:
                        continue
                    _sb = max(int(x.b_mm) for x in _alist)
                    _sh = max(int(x.h_mm) for x in _alist)
                    _grouped_lines.setdefault((_adir, _len_mm, _sb, _sh), []).append(_aline)

                for (_adir, _len_mm, _sb, _sh), _axes_list in _grouped_lines.items():
                    _cnt_dir, _d_dir, _src_dir = (dk_cnt_x, dk_d_x, dk_src_x) if _adir == "X" else (dk_cnt_y, dk_d_y, dk_src_y)
                    _hook_sub = max(200, _sh - 80)
                    _ax_txt = ", ".join(sorted(_axes_list))
                    _el_name = f"{_sub_lbl} phương {_adir} — Trục {_ax_txt} ({_sb}×{_sh})"
                    _n_lines = len(_axes_list)
                    _add(
                        "Đà kiềng",
                        _el_name,
                        f"Thép dọc trên/dưới ({_cnt_dir}Ø{_d_dir})",
                        _d_dir,
                        "U_HOOK_2",
                        {"a": _len_mm + 200, "b": _hook_sub, "c": _hook_sub},
                        _cnt_dir,
                        _n_lines,
                        _src_dir,
                        g_main,
                    )
                    _add(
                        "Đà kiềng",
                        _el_name,
                        f"Thép đai {_sub_lbl.lower()} (Ø8a150)",
                        8,
                        "STIRRUP_135",
                        {"a": max(100, _sb - 50), "b": max(150, _sh - 50)},
                        int(math.ceil(_len_mm / 150.0)) + 1,
                        _n_lines,
                        _src_dir,
                        g_stir,
                    )
    except Exception:
        _used_sub_v2 = False

    if not _used_sub_v2:
        if w_tot_mm > 0 and n_x_lines > 0:
            _add(
                "Đà kiềng",
                f"Đà kiềng phương X ({tie_beam_b_mm}×{tie_beam_h_mm})",
                f"Thép dọc trên/dưới ({dk_cnt_x}Ø{dk_d_x})",
                dk_d_x,
                "U_HOOK_2",
                {"a": w_tot_mm + 200, "b": dk_hook, "c": dk_hook},
                dk_cnt_x,
                n_x_lines,
                dk_src_x,
                g_main,
            )
            _add(
                "Đà kiềng",
                f"Đà kiềng phương X ({tie_beam_b_mm}×{tie_beam_h_mm})",
                "Thép đai đà kiềng (Ø8a150)",
                8,
                "STIRRUP_135",
                {"a": max(100, tie_beam_b_mm - 50), "b": max(150, tie_beam_h_mm - 50)},
                int(math.ceil(w_tot_mm / 150.0)) + 1,
                n_x_lines,
                dk_src_x,
                g_stir,
            )
        if l_tot_mm > 0 and n_y_lines > 0 and info.soil.foundation_type != "Móng băng":
            _add(
                "Đà kiềng",
                f"Đà kiềng phương Y ({tie_beam_b_mm}×{tie_beam_h_mm})",
                f"Thép dọc trên/dưới ({dk_cnt_y}Ø{dk_d_y})",
                dk_d_y,
                "U_HOOK_2",
                {"a": l_tot_mm + 200, "b": dk_hook, "c": dk_hook},
                dk_cnt_y,
                n_y_lines,
                dk_src_y,
                g_main,
            )
            _add(
                "Đà kiềng",
                f"Đà kiềng phương Y ({tie_beam_b_mm}×{tie_beam_h_mm})",
                "Thép đai đà kiềng (Ø8a150)",
                8,
                "STIRRUP_135",
                {"a": max(100, tie_beam_b_mm - 50), "b": max(150, tie_beam_h_mm - 50)},
                int(math.ceil(l_tot_mm / 150.0)) + 1,
                n_y_lines,
                "🤖 Mặc định",
                g_stir,
            )
