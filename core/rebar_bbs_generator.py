"""
Bộ sinh Bảng thống kê cốt thép chi tiết theo Số hiệu (SH1, SH2...) từ ProjectInfo + ProjectResults
(ưu tiên thép người dùng tự chọn ở Bước 4), sinh biểu đồ cắt thép 11.7m và xuất Excel Detail thi công.
"""

import io
import logging
import math
import re
from typing import Any, Dict, List, Optional, Tuple

import plotly.graph_objects as go

from core.design.continuous_beam_design import group_beam_lines
from core.design.foundation_design import ensure_pile_cap_cage_fields
from core.design.rebar_user_check import parse_mesh_label, parse_stirrup_label
from core.rebar_bbs_cutting import (
    STANDARD_BAR_LENGTH_M,
    RebarMarkItem,
    build_bbs_table_rows,
    calc_developed_length_mm,
    optimize_rebar_cutting,
    summarize_bbs_by_diameter,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults

logger = logging.getLogger(__name__)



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


def generate_project_bbs_items(
    info: ProjectInfo,
    results: ProjectResults,
    tie_beam_b_mm: int = 200,
    tie_beam_h_mm: int = 350,
    tie_beam_d_mm: int = 16,
) -> List[RebarMarkItem]:
    """
    Sinh toàn bộ danh sách thanh thép chi tiết theo số hiệu (SH1, SH2...) cho toàn công trình.
    Tự động đọc trực tiếp phương án hiệu lực (ưu tiên thép người dùng chọn, chưa chọn lấy mặc định).
    """
    items: List[RebarMarkItem] = []
    seq = 1
    g_main = info.materials.main_rebar_grade
    g_slab = info.materials.slab_rebar_grade
    g_stir = info.materials.stirrup_rebar_grade

    def _add(
        group: str,
        elem: str,
        pos: str,
        d_mm: int,
        shape: str,
        dims: Dict[str, int],
        bars_per_el: int,
        el_count: int = 1,
        src: str = "🤖 Mặc định",
        grade: Optional[str] = None,
    ) -> None:
        nonlocal seq
        if bars_per_el <= 0 or el_count <= 0:
            return
        d_i = max(6, int(d_mm))
        steel_g = grade or (g_stir if d_i <= 8 else g_main)
        l_dev = calc_developed_length_mm(shape, dims, d_i)
        items.append(
            RebarMarkItem(
                mark=f"SH{seq}",
                component_group=group,
                element_name=elem,
                position_note=pos,
                diameter_mm=d_i,
                shape_code=shape,
                dims_mm=dims,
                bar_length_mm=l_dev,
                bars_per_element=int(bars_per_el),
                element_count=int(el_count),
                source_tag=src,
                steel_grade=steel_g,
            )
        )
        seq += 1

    # Ánh xạ cốt thép cột tầng trệt theo trục để sinh thép chờ cổ cột khớp 100%
    ground_col_map: Dict[str, Tuple[int, int, str]] = {}
    ground_story = info.stories[0].name if info.stories else ""
    for c in results.column_results:
        if c.get("story_name") == ground_story:
            ax = str(c.get("axis_label", "")).strip()
            if ax:
                ground_col_map[ax] = (
                    int(c.get("rebar_count", 4)),
                    int(c.get("rebar_diam_mm", 16)),
                    str(c.get("rebar_source", "🤖 Mặc định")),
                )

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

            # Thép chờ cổ cột cắm vào đế móng / đài cọc
            c_cnt, c_d, c_src = ground_col_map.get(ax_id, (4, 16, src))
            for _nk_r in getattr(results, "neck_column_results", None) or []:
                if str(_nk_r.get("axis_label", "")) == str(ax_id):
                    _nk_cnt = int(_nk_r.get("rebar_count", 0) or 0)
                    _nk_d = int(_nk_r.get("rebar_diam_mm", 0) or 0)
                    if _nk_cnt * (_nk_d ** 2) >= c_cnt * (c_d ** 2) and _nk_cnt >= 4 and _nk_d >= 12:
                        c_cnt, c_d, c_src = _nk_cnt, _nk_d, "🤖 Mặc định"
                    break
            df_mm = int(round(float(info.soil.foundation_depth_m or 1.5) * 1000))
            neck_cfg_m = getattr(info.soil, "foundation_neck_height_m", None)
            if neck_cfg_m is not None:
                _h_raw = (r.get("H_m") or r.get("H_cap_m") or 0.5) if isinstance(r, dict) else 0.5
                h_embed_mm = max(350, int(round(float(_h_raw) * 1000)) - 100)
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
            _add(
                "Móng",
                f"Cổ cột {_ax_g} ({_bc}×{_hc})",
                f"Thép chờ cổ cột ({_n_c}Ø{_d_c}, cổ {_neck_h_mm}mm + nối 40d)",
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
                f"Cổ cột {_ax_g} ({_bc}×{_hc})",
                "Thép đai cổ cột (Ø8a100)",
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
        _sub_groups = [
            ("Giằng móng", _res_sub_bbs.active_tie_beams),
            ("Đà kiềng", _res_sub_bbs.active_plinth_beams),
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

    # ==========================================================================
    # 3. CỘT KHUNG (THEO TỪNG ĐOẠN CỘT & TẦNG)
    # ==========================================================================
    for c in results.column_results:
        cid = str(c.get("col_id", "C1"))
        st_name = str(c.get("story_name", ""))
        src = str(c.get("rebar_source", "🤖 Mặc định"))
        b_mm = int(c.get("b_mm", 220))
        h_mm = int(c.get("h_mm", 300))
        H_mm = int(round(float(c.get("height_m") or 0.0) * 1000)) or _story_height_mm(info, st_name)
        cnt = max(4, int(c.get("rebar_count", 4)))
        d = int(c.get("rebar_diam_mm", 16))
        is_top = _is_top_story(info, st_name)

        if is_top:
            _add(
                "Cột",
                f"{cid} ({st_name})",
                f"Thép dọc cột mái neo bẻ mỏ ({cnt}Ø{d})",
                d,
                "L_HOOK_1",
                {"a": max(1000, H_mm - 50), "b": max(250, 20 * d)},
                cnt,
                1,
                src,
                g_main,
            )
        else:
            _add(
                "Cột",
                f"{cid} ({st_name})",
                f"Thép dọc cột kèm nối chồng 40d ({cnt}Ø{d})",
                d,
                "STRAIGHT",
                {"a": H_mm + 40 * d},
                cnt,
                1,
                src,
                g_main,
            )

        sd, s_sup, s_mid = parse_stirrup_label(c.get("stirrup_label", ""), 8, 100, 200)
        z_dense = min(H_mm, int(2 * max(H_mm / 6.0, h_mm, 500)))
        z_mid = max(0, H_mm - z_dense)
        n_st = int(math.ceil(z_dense / max(50, s_sup))) + int(math.ceil(z_mid / max(50, s_mid))) + 2
        _add(
            "Cột",
            f"{cid} ({st_name})",
            f"Thép đai bao ngoài ({c.get('stirrup_label', f'Ø{sd}a{s_sup}/{s_mid}')})",
            sd,
            "STIRRUP_135",
            {"a": max(100, b_mm - 50), "b": max(100, h_mm - 50)},
            n_st,
            1,
            src,
            g_stir,
        )
        if cnt >= 6:
            _add(
                "Cột",
                f"{cid} ({st_name})",
                f"Đai C giữ thanh giữa (Ø{sd}a{s_sup}/{s_mid})",
                sd,
                "C_LINK_135",
                {"a": max(100, min(b_mm, h_mm) - 50)},
                n_st,
                1,
                src,
                g_stir,
            )

    # ==========================================================================
    # 4. HỆ DẦM (PHÂN TÁCH CHUẨN DẦM ĐƠN 1 NHỊP & DẦM LIÊN TỤC N NHỊP)
    # ==========================================================================
    beam_lines = group_beam_lines(info, results.beam_results)
    col_w_mm = max(200, int(info.preliminary.col_h_mm or 250))

    for ln in beam_lines:
        spans = ln["spans"]
        st_name = ln["story_name"]
        is_cont = bool(ln["is_continuous"])

        if not is_cont:
            bm = spans[0]
            bid = str(bm.get("beam_id", "D1"))
            src = str(bm.get("rebar_source", "🤖 Mặc định"))
            L_mm = max(1000, int(round(float(bm.get("span_m", 4.0) or 4.0) * 1000)))
            b_mm = int(bm.get("b_mm", 200))
            h_mm = int(bm.get("h_mm", 400))
            hook_b = max(180, h_mm - 80)

            tl = bm.get("top_left", {})
            bm_mid = bm.get("bot_mid", {})
            tr = bm.get("top_right", {})
            sh = bm.get("shear", {})

            t_mc, t_md = max(2, int(tl.get("main_count", 2))), int(tl.get("main_diam_mm", 16))
            _add("Dầm", f"{bid} [Dầm đơn] ({st_name})", f"Thép trên chạy suốt ({t_mc}Ø{t_md})", t_md, "U_HOOK_2", {"a": L_mm + 200, "b": hook_b, "c": hook_b}, t_mc, 1, src, g_main)

            tl_ac, tl_ad = int(tl.get("add_count", 0)), int(tl.get("add_diam_mm", 0))
            if tl_ac > 0 and tl_ad > 0:
                _add("Dầm", f"{bid} [Dầm đơn] ({st_name})", f"Thép tăng cường gối biên trái L/3 ({tl_ac}Ø{tl_ad})", tl_ad, "L_HOOK_1", {"a": int(round(L_mm / 3.0)) + 200, "b": hook_b}, tl_ac, 1, src, g_main)

            tr_ac, tr_ad = int(tr.get("add_count", 0)), int(tr.get("add_diam_mm", 0))
            if tr_ac > 0 and tr_ad > 0:
                _add("Dầm", f"{bid} [Dầm đơn] ({st_name})", f"Thép tăng cường gối biên phải L/3 ({tr_ac}Ø{tr_ad})", tr_ad, "L_HOOK_1", {"a": int(round(L_mm / 3.0)) + 200, "b": hook_b}, tr_ac, 1, src, g_main)

            b_mc, b_md = max(2, int(bm_mid.get("main_count", 2))), int(bm_mid.get("main_diam_mm", 16))
            _add("Dầm", f"{bid} [Dầm đơn] ({st_name})", f"Thép dưới chạy suốt ({b_mc}Ø{b_md})", b_md, "U_HOOK_2", {"a": L_mm + 200, "b": max(180, 15 * b_md), "c": max(180, 15 * b_md)}, b_mc, 1, src, g_main)

            bm_ac, bm_ad = int(bm_mid.get("add_count", 0)), int(bm_mid.get("add_diam_mm", 0))
            if bm_ac > 0 and bm_ad > 0:
                _add("Dầm", f"{bid} [Dầm đơn] ({st_name})", f"Thép tăng cường nhịp 0.75L ({bm_ac}Ø{bm_ad})", bm_ad, "STRAIGHT", {"a": int(round(0.75 * L_mm))}, bm_ac, 1, src, g_main)

            sd_p, ss_p, sm_p = parse_stirrup_label(sh.get("label", ""), 8, 100, 200)
            sd = int(sh.get("diam_mm") or sh.get("stirrup_diam_mm") or sd_p)
            s_sup = int(sh.get("s_sup_mm") or sh.get("spacing_support_mm") or sh.get("s_support_mm") or ss_p)
            s_mid = int(sh.get("s_mid_mm") or sh.get("spacing_mid_mm") or sh.get("s_midspan_mm") or sm_p)
            n_legs = int(sh.get("n_legs") or sh.get("legs") or 2)
            n_st_bm = int(math.ceil((0.5 * L_mm) / max(50, s_sup))) + int(math.ceil((0.5 * L_mm) / max(50, s_mid))) + 2
            _add("Dầm", f"{bid} [Dầm đơn] ({st_name})", f"Thép đai dầm ({sh.get('label', f'Ø{sd}a{s_sup}/{s_mid}')})", sd, "STIRRUP_135", {"a": max(100, b_mm - 50), "b": max(150, h_mm - 50)}, n_st_bm, 1, src, g_stir)
            if n_legs >= 3:
                _add("Dầm", f"{bid} [Dầm đơn] ({st_name})", f"Đai nhánh phụ ({n_legs - 2} nhánh Ø{sd})", sd, "C_LINK_135", {"a": max(150, h_mm - 50)}, n_st_bm * (n_legs - 2), 1, src, g_stir)
        else:
            # DẦM LIÊN TỤC (N >= 2 NHỊP): Bóc thép chạy suốt toàn tuyến & thép mũ gối giữa chạy thẳng xuyên cột!
            n_sp = len(spans)
            line_elem = f"Tuyến {ln['axis_name']} ({ln['span_range_label']}) [LT {n_sp} nhịp] ({st_name})"
            line_src = "✍️ Người dùng chọn" if any(str(s.get("rebar_source", "")).startswith("✍️") for s in spans) else "🤖 Mặc định"
            span_L_mms = [max(1000, int(round(float(sp.get("span_m", 4.0) or 4.0) * 1000))) for sp in spans]
            total_L_mm = sum(span_L_mms)
            h_first = int(spans[0].get("h_mm", 400))
            h_last = int(spans[-1].get("h_mm", 400))
            hook_l = max(180, h_first - 80)
            hook_r = max(180, h_last - 80)

            t_mc = max(2, int(spans[0]["top_left"].get("main_count", 2)))
            t_md = int(spans[0]["top_left"].get("main_diam_mm", 16))
            _add(
                "Dầm",
                line_elem,
                f"Thép trên chạy suốt toàn tuyến {n_sp} nhịp ({t_mc}Ø{t_md}, neo 2 gối biên)",
                t_md,
                "U_HOOK_2",
                {"a": total_L_mm + 200, "b": hook_l, "c": hook_r},
                t_mc,
                1,
                line_src,
                g_main,
            )

            b_mc = max(2, int(spans[0]["bot_mid"].get("main_count", 2)))
            b_md = int(spans[0]["bot_mid"].get("main_diam_mm", 16))
            _add(
                "Dầm",
                line_elem,
                f"Thép dưới chạy suốt toàn tuyến {n_sp} nhịp ({b_mc}Ø{b_md}, neo 2 gối biên)",
                b_md,
                "U_HOOK_2",
                {"a": total_L_mm + 200, "b": max(180, 15 * b_md), "c": max(180, 15 * b_md)},
                b_mc,
                1,
                line_src,
                g_main,
            )

            # Gối biên trái (nhịp 0)
            tl0 = spans[0].get("top_left", {})
            if int(tl0.get("add_count", 0)) > 0 and int(tl0.get("add_diam_mm", 0)) > 0:
                ac, ad = int(tl0["add_count"]), int(tl0["add_diam_mm"])
                _add("Dầm", line_elem, f"Tăng cường gối biên {spans[0].get('left_support_name', 'trái')} L/3 ({ac}Ø{ad})", ad, "L_HOOK_1", {"a": int(round(span_L_mms[0] / 3.0)) + 200, "b": hook_l}, ac, 1, str(spans[0].get("rebar_source", line_src)), g_main)

            # Từng GỐI GIỮA (k = 1 .. n_sp - 1): 1 thanh thẳng xuyên cột sang 2 bên (L_{k-1}/3 + b_cột + L_k/3)
            for k in range(1, n_sp):
                z_l = spans[k - 1].get("top_right", {})
                z_r = spans[k].get("top_left", {})
                ac_l, ad_l = int(z_l.get("add_count", 0)), int(z_l.get("add_diam_mm", 0))
                ac_r, ad_r = int(z_r.get("add_count", 0)), int(z_r.get("add_diam_mm", 0))
                if (ac_l * ad_l * ad_l) >= (ac_r * ad_r * ad_r):
                    ac_g, ad_g = ac_l, ad_l
                else:
                    ac_g, ad_g = ac_r, ad_r
                if ac_g > 0 and ad_g > 0:
                    len_sup_mm = int(round(span_L_mms[k - 1] / 3.0 + col_w_mm + span_L_mms[k] / 3.0))
                    sup_lbl = spans[k].get("left_support_name", f"Gối {k + 1}")
                    _add(
                        "Dầm",
                        line_elem,
                        f"Tăng cường gối giữa {sup_lbl} xuyên cột L/3+L/3 ({ac_g}Ø{ad_g})",
                        ad_g,
                        "STRAIGHT",
                        {"a": len_sup_mm},
                        ac_g,
                        1,
                        str(spans[k].get("rebar_source", line_src)),
                        g_main,
                    )

            # Gối biên phải (nhịp cuối)
            trn = spans[-1].get("top_right", {})
            if int(trn.get("add_count", 0)) > 0 and int(trn.get("add_diam_mm", 0)) > 0:
                ac, ad = int(trn["add_count"]), int(trn["add_diam_mm"])
                _add("Dầm", line_elem, f"Tăng cường gối biên {spans[-1].get('right_support_name', 'phải')} L/3 ({ac}Ø{ad})", ad, "L_HOOK_1", {"a": int(round(span_L_mms[-1] / 3.0)) + 200, "b": hook_r}, ac, 1, str(spans[-1].get("rebar_source", line_src)), g_main)

            # Tăng cường giữa nhịp (dưới) & Cốt đai theo từng nhịp của tuyến liên tục
            for k, bm in enumerate(spans):
                bid = str(bm.get("beam_id", f"D{k + 1}"))
                src = str(bm.get("rebar_source", line_src))
                Lk_mm = span_L_mms[k]
                b_mm = int(bm.get("b_mm", 200))
                h_mm = int(bm.get("h_mm", 400))
                bm_mid = bm.get("bot_mid", {})
                sh = bm.get("shear", {})

                bm_ac, bm_ad = int(bm_mid.get("add_count", 0)), int(bm_mid.get("add_diam_mm", 0))
                if bm_ac > 0 and bm_ad > 0:
                    _add("Dầm", f"{bid} [Nhịp {k + 1}/{n_sp}] ({st_name})", f"Tăng cường giữa nhịp 0.75L ({bm_ac}Ø{bm_ad})", bm_ad, "STRAIGHT", {"a": int(round(0.75 * Lk_mm))}, bm_ac, 1, src, g_main)

                sd_p, ss_p, sm_p = parse_stirrup_label(sh.get("label", ""), 8, 100, 200)
                sd = int(sh.get("diam_mm") or sh.get("stirrup_diam_mm") or sd_p)
                s_sup = int(sh.get("s_sup_mm") or sh.get("spacing_support_mm") or sh.get("s_support_mm") or ss_p)
                s_mid = int(sh.get("s_mid_mm") or sh.get("spacing_mid_mm") or sh.get("s_midspan_mm") or sm_p)
                n_legs = int(sh.get("n_legs") or sh.get("legs") or 2)
                n_st_bm = int(math.ceil((0.5 * Lk_mm) / max(50, s_sup))) + int(math.ceil((0.5 * Lk_mm) / max(50, s_mid))) + 2
                _add("Dầm", f"{bid} [Nhịp {k + 1}/{n_sp}] ({st_name})", f"Thép đai nhịp ({sh.get('label', f'Ø{sd}a{s_sup}/{s_mid}')})", sd, "STIRRUP_135", {"a": max(100, b_mm - 50), "b": max(150, h_mm - 50)}, n_st_bm, 1, src, g_stir)
                if n_legs >= 3:
                    _add("Dầm", f"{bid} [Nhịp {k + 1}/{n_sp}] ({st_name})", f"Đai nhánh phụ ({n_legs - 2} nhánh Ø{sd})", sd, "C_LINK_135", {"a": max(150, h_mm - 50)}, n_st_bm * (n_legs - 2), 1, src, g_stir)

    # ==========================================================================
    # 5. BẢN SÀN BTCT & BAN CÔNG
    # ==========================================================================
    for sl in results.slab_results:
        pid = str(sl.get("full_panel_id") or sl.get("panel_id", "S1"))
        st_name = str(sl.get("story_name", ""))
        src = str(sl.get("rebar_source", "🤖 Mặc định"))
        lx_mm = max(500, int(round(float(sl.get("lx_m", 4.0) or 4.0) * 1000)))
        ly_mm = max(500, int(round(float(sl.get("ly_m", 4.0) or 4.0) * 1000)))
        h_mm = max(80, int(sl.get("thickness_mm", 120)))
        l_short, l_long = min(lx_mm, ly_mm), max(lx_mm, ly_mm)
        leg_h = max(70, h_mm - 40)
        is_cant = ("công xôn" in str(sl.get("slab_type", "")).lower()) or pid.upper().startswith("BC")

        bs = sl.get("bot_short", {})
        bl = sl.get("bot_long", {})
        ts = sl.get("top_short", {})
        tl_s = sl.get("top_long", {})

        def _resolve_mesh(z_dict: Dict[str, Any], def_d: int, def_s: int) -> Tuple[int, int]:
            lbl_s = str(z_dict.get("label", "") or "")
            if lbl_s:
                pd_v, ps_v = parse_mesh_label(lbl_s, -1, -1)
                if pd_v > 0 and ps_v > 0:
                    return pd_v, ps_v
            return int(z_dict.get("diam_mm") or z_dict.get("diameter_mm") or def_d), int(z_dict.get("spacing_mm") or def_s)

        d_bs, s_bs = _resolve_mesh(bs, 10, 150)
        d_bl, s_bl = _resolve_mesh(bl, 10, 200)
        d_ts, s_ts = _resolve_mesh(ts, 10, 150)
        d_tl, s_tl = _resolve_mesh(tl_s, 10, 200)

        area_sl_m2 = max(1e-6, (lx_mm / 1000.0) * (ly_mm / 1000.0))
        unsub_v_m2 = float(sl.get("unsubtracted_void_m2", 0.0) or 0.0)
        net_ratio = max(0.15, (area_sl_m2 - unsub_v_m2) / area_sl_m2) if unsub_v_m2 > 1e-6 else 1.0

        # Thép dưới lớp 1 (phương ngắn)
        n_bs = max(2, int(round((int(math.ceil(l_long / max(80, s_bs))) + 1) * net_ratio)))
        _add(
            "Bản sàn",
            f"{pid} ({st_name})",
            f"Thép dưới L1 phương ngắn ({bs.get('label', f'Ø{d_bs}a{s_bs}')})",
            d_bs,
            "U_HOOK_2",
            {"a": l_short + 150, "b": leg_h, "c": leg_h},
            n_bs,
            1,
            src,
            g_slab,
        )

        # Thép dưới lớp 2 (phương dài)
        n_bl = max(2, int(round((int(math.ceil(l_short / max(80, s_bl))) + 1) * net_ratio)))
        _add(
            "Bản sàn",
            f"{pid} ({st_name})",
            f"Thép dưới L2 phương dài ({bl.get('label', f'Ø{d_bl}a{s_bl}')})",
            d_bl,
            "U_HOOK_2",
            {"a": l_long + 150, "b": leg_h, "c": leg_h},
            n_bl,
            1,
            src,
            g_slab,
        )

        if is_cant:
            # Ban công: thép mũ chịu kéo trên dài toàn nhịp công xôn + neo vào trong 1.5*Lx
            cap_len = int(round(lx_mm * 2.5))
            n_ts = int(math.ceil(ly_mm / max(80, s_ts))) + 1
            _add(
                "Bản sàn",
                f"{pid} ({st_name})",
                f"Thép trên chịu kéo ban công ({ts.get('label', f'Ø{d_ts}a{s_ts}')})",
                d_ts,
                "U_TOP_CAP",
                {"a": cap_len, "b": leg_h, "c": leg_h},
                n_ts,
                1,
                src,
                g_slab,
            )
            n_dist_bc = int(math.ceil(lx_mm / 200.0)) + 1
            _add(
                "Bản sàn",
                f"{pid} ({st_name})",
                "Thép phân bố lớp trên ban công (Ø8a200)",
                8,
                "STRAIGHT",
                {"a": ly_mm},
                n_dist_bc,
                1,
                src,
                g_stir,
            )
        else:
            # Thép mũ gối phương ngắn (2 biên dọc cạnh dài, vươn L/4 + neo 250mm)
            cap_s = max(800, int(round(l_short / 4.0)) + 250)
            n_ts = max(2, int(round(2 * (int(math.ceil(l_long / max(80, s_ts))) + 1) * net_ratio)))
            _add(
                "Bản sàn",
                f"{pid} ({st_name})",
                f"Thép mũ gối L1 - 2 biên ({ts.get('label', f'Ø{d_ts}a{s_ts}')})",
                d_ts,
                "U_TOP_CAP",
                {"a": cap_s, "b": leg_h, "c": leg_h},
                n_ts,
                1,
                src,
                g_slab,
            )

            # Thép mũ gối phương dài (2 biên dọc cạnh ngắn)
            cap_l = max(800, int(round(l_short / 4.0)) + 250)
            n_tl = max(2, int(round(2 * (int(math.ceil(l_short / max(80, s_tl))) + 1) * net_ratio)))
            _add(
                "Bản sàn",
                f"{pid} ({st_name})",
                f"Thép mũ gối L2 - 2 biên ({tl_s.get('label', f'Ø{d_tl}a{s_tl}')})",
                d_tl,
                "U_TOP_CAP",
                {"a": cap_l, "b": leg_h, "c": leg_h},
                n_tl,
                1,
                src,
                g_slab,
            )

        # Thép gia cường mép lỗ mở cầu thang (2Ø12 mỗi mép cắt sàn, neo 40d = 480mm mỗi đầu)
        for fe in (sl.get("opening_free_edges") or []):
            len_gc_mm = max(800, int(round((float(fe.get("length_m", 1.0) or 1.0) + 0.96) * 1000)))
            side_lbl = str(fe.get("side", "") or "").strip()
            _add(
                "Bản sàn",
                f"{pid} ({st_name})",
                f"Thép gia cường mép lỗ thang {side_lbl} (2Ø12)".replace("  ", " "),
                12,
                "STRAIGHT",
                {"a": len_gc_mm},
                2,
                1,
                src,
                g_slab,
            )

    # ==========================================================================
    # 5b. SÀN TẦNG 1 (CỐT ±0.000 — CHỊU LỰC TRÊN ĐÀ KIỀNG HOẶC NỀN CẤU TẠO)
    # ==========================================================================
    try:
        from core.boq.concrete_boq import get_ground_slab_boq_details
        from ui.components.p1_ground_slab import get_or_sync_ground_slab

        _gslab_det = get_ground_slab_boq_details(info)
        if _gslab_det.get("has_ground_slab") and _gslab_det.get("has_concrete") and float(_gslab_det.get("area_m2", 0.0) or 0.0) > 0.1:
            _gcfg_bbs = get_or_sync_ground_slab(info)
            _is_g_struct = bool(_gslab_det.get("is_structural", False))
            _g_cnt = 0
            for _ix, _lx_m in enumerate(info.grid.x_spans_m):
                for _iy, _ly_m in enumerate(info.grid.y_spans_m):
                    _kb = f"{_ix}-{_iy}"
                    _md = _gcfg_bbs["bay_modes"].get(_kb, "Sàn chính")
                    if _md == "Trống":
                        continue
                    _g_cnt += 1
                    _hs_g = max(80, int(_gcfg_bbs["bay_thickness_mm"].get(_kb, 100) or 100))
                    _lx_mm = int(round(float(_lx_m) * 1000))
                    _ly_mm = int(round(float(_ly_m) * 1000))
                    _leg_g = max(60, _hs_g - 35)
                    _el_g = f"S1-{_g_cnt} (Sàn Tầng 1 ±0.00)"
                    if _is_g_struct:
                        # Sàn BTCT chịu lực trên đà kiềng: 2 lớp Ø10a150 cả 2 phương (khớp 100% rebar_boq.py)
                        _nx_g = int(math.ceil(_ly_mm / 150.0)) + 1
                        _ny_g = int(math.ceil(_lx_mm / 150.0)) + 1
                        _add("Bản sàn", _el_g, "Thép lớp dưới phương X (Ø10a150)", 10, "U_HOOK_2", {"a": _lx_mm + 150, "b": _leg_g, "c": _leg_g}, _nx_g, 1, "🤖 Mặc định", g_slab)
                        _add("Bản sàn", _el_g, "Thép lớp dưới phương Y (Ø10a150)", 10, "U_HOOK_2", {"a": _ly_mm + 150, "b": _leg_g, "c": _leg_g}, _ny_g, 1, "🤖 Mặc định", g_slab)
                        _add("Bản sàn", _el_g, "Thép lớp trên phương X (Ø10a150)", 10, "U_TOP_CAP", {"a": _lx_mm + 150, "b": _leg_g, "c": _leg_g}, _nx_g, 1, "🤖 Mặc định", g_slab)
                        _add("Bản sàn", _el_g, "Thép lớp trên phương Y (Ø10a150)", 10, "U_TOP_CAP", {"a": _ly_mm + 150, "b": _leg_g, "c": _leg_g}, _ny_g, 1, "🤖 Mặc định", g_slab)
                    else:
                        # Sàn nền BTCT cấu tạo trên nền đầm chặt: 1 lớp Ø8a200 cả 2 phương
                        _nx_g = int(math.ceil(_ly_mm / 200.0)) + 1
                        _ny_g = int(math.ceil(_lx_mm / 200.0)) + 1
                        _add("Bản sàn", _el_g, "Thép cấu tạo nền phương X (Ø8a200)", 8, "STRAIGHT", {"a": _lx_mm + 100}, _nx_g, 1, "🤖 Mặc định", g_stir)
                        _add("Bản sàn", _el_g, "Thép cấu tạo nền phương Y (Ø8a200)", 8, "STRAIGHT", {"a": _ly_mm + 100}, _ny_g, 1, "🤖 Mặc định", g_stir)
    except Exception as exc:
        logger.warning("Không thể tạo số hiệu thép (BBS) cho Sàn Tầng 1: %s", exc, exc_info=True)

    # ==========================================================================
    # 6. CẦU THANG BỘ (5 DẠNG) & DẦM CHIẾU NGHỈ
    # ==========================================================================
    if results.stair_results:
        st_r = results.stair_results[0]
        src = str(st_r.get("rebar_source", "🤖 Mặc định"))
        sw = info.stairwell
        n_stories_st = max(1, (int(sw.end_story_index) - int(sw.start_story_index) + 1) if sw.enabled else (info.num_stories - 1))
        st_code = str(st_r.get("stair_type_code", "2_ve_chu_U"))
        n_fl_per_st = max(1, int(st_r.get("num_flights", 2) or 2))
        n_land_per_st = max(0, int(st_r.get("num_landings", 1) if st_r.get("num_landings") is not None else 1))
        has_dcn_st = bool(st_r.get("has_landing_beam", True))
        n_flights_total = max(1, n_fl_per_st * n_stories_st)

        calc_span_mm = int(round(float(st_r.get("calc_span_m", 3.6) or 3.6) * 1000))
        fw_mm = int(round(float(sw.flight_width_m or 1.05) * 1000))
        lw_mm = 0 if (st_code == "1_ve_thang" or n_land_per_st == 0) else int(round(float(sw.landing_width_m or 1.10) * 1000))
        well_mm = int(round(float(st_r.get("well_width_m", 2.4) or 2.4) * 1000))
        waist_mm = int(sw.waist_mm or 120)
        dcn_h_mm = int(st_r.get("landing_beam_h_mm", sw.landing_beam_h_mm or 300))

        bd, bs = parse_mesh_label(st_r.get("main_bot_label", ""), 10, 120)
        td, ts = parse_mesh_label(st_r.get("top_sup_label", ""), 10, 150)
        dd, ds = parse_mesh_label(st_r.get("dist_rebar_label", ""), 8, 200)

        slope_len_mm = max(1500, int(round(calc_span_mm * 1.15)) - lw_mm)
        n_bot_st = int(math.ceil(fw_mm / max(80, bs))) + 1
        _add(
            "Cầu thang",
            f"Bản thang ({n_stories_st} tầng / {n_flights_total} vế)",
            f"Thép chịu lực lớp dưới bản thang ({st_r.get('main_bot_label', f'Ø{bd}a{bs}')})",
            bd,
            "STAIR_Z",
            {"a": max(600, lw_mm), "b": slope_len_mm, "c": max(600, lw_mm)},
            n_bot_st,
            n_flights_total,
            src,
            g_slab,
        )

        n_top_st = int(math.ceil(fw_mm / max(80, ts))) + 1
        _add(
            "Cầu thang",
            f"Bản thang ({n_stories_st} tầng / {n_flights_total} vế)",
            f"Thép mũ gối chiếu nghỉ & chiếu tới ({st_r.get('top_sup_label', f'Ø{td}a{ts}')})",
            td,
            "U_TOP_CAP",
            {"a": max(1100, lw_mm + 450), "b": max(80, waist_mm - 30), "c": max(80, waist_mm - 30)},
            n_top_st * 2,
            n_flights_total,
            src,
            g_slab,
        )

        n_dist_st = int(math.ceil((slope_len_mm + lw_mm) / max(100, ds))) + 1
        _add(
            "Cầu thang",
            f"Bản thang ({n_stories_st} tầng / {n_flights_total} vế)",
            f"Thép phân bố ngang bản thang ({st_r.get('dist_rebar_label', f'Ø{dd}a{ds}')})",
            dd,
            "STRAIGHT",
            {"a": max(700, fw_mm - 50)},
            n_dist_st,
            n_flights_total,
            src,
            g_slab if dd >= 10 else g_stir,
        )

        # Bản gấp khúc ziczac bổ sung thêm 1 lớp thép trên chạy dọc vế bậc
        if st_code == "ban_gap_khuc":
            _add(
                "Cầu thang",
                f"Bản thang gấp khúc ({n_stories_st} tầng / {n_flights_total} vế)",
                f"Thép lớp trên chạy dọc ziczac ({st_r.get('top_sup_label', f'Ø{td}a{ts}')})",
                td,
                "STAIR_Z",
                {"a": max(600, lw_mm), "b": int(round(slope_len_mm * 1.25)), "c": max(600, lw_mm)},
                n_top_st,
                n_flights_total,
                src,
                g_slab,
            )

        # Dầm chiếu nghỉ (nếu dạng thang có DCN: 1 DCN/tầng cho U/L, 2 DCN/tầng cho 3 vế)
        if has_dcn_st and n_land_per_st > 0:
            n_dcn_tot = n_stories_st * n_land_per_st
            n_dt, d_dt = _extract_n_diam(st_r.get("landing_beam_top", ""), 2, 16)
            n_db, d_db = _extract_n_diam(st_r.get("landing_beam_bot", ""), 2, 16)
            sd_dcn, s_dcn_sup, _ = parse_stirrup_label(st_r.get("landing_beam_stirrup", ""), 8, 150, 150)
            _add(
                "Cầu thang",
                f"Dầm chiếu nghỉ DCN (200×{dcn_h_mm})",
                f"Thép dọc trên DCN ({n_dt}Ø{d_dt})",
                d_dt,
                "U_HOOK_2",
                {"a": well_mm + 200, "b": max(180, dcn_h_mm - 70), "c": max(180, dcn_h_mm - 70)},
                n_dt,
                n_dcn_tot,
                src,
                g_main,
            )
            _add(
                "Cầu thang",
                f"Dầm chiếu nghỉ DCN (200×{dcn_h_mm})",
                f"Thép dọc dưới DCN ({n_db}Ø{d_db})",
                d_db,
                "U_HOOK_2",
                {"a": well_mm + 200, "b": max(180, dcn_h_mm - 70), "c": max(180, dcn_h_mm - 70)},
                n_db,
                n_dcn_tot,
                src,
                g_main,
            )
            _add(
                "Cầu thang",
                f"Dầm chiếu nghỉ DCN (200×{dcn_h_mm})",
                f"Thép đai DCN (Ø{sd_dcn}a{s_dcn_sup})",
                sd_dcn,
                "STIRRUP_135",
                {"a": 150, "b": max(150, dcn_h_mm - 50)},
                int(math.ceil(well_mm / max(80, s_dcn_sup))) + 1,
                n_dcn_tot,
                src,
                g_stir,
            )

    # --- BỔ SUNG: Thép dọc sườn xoắn dầm biên ban công ---
    for br in (results.beam_results or []):
        tor = br.get("torsion") or {}
        if not tor.get("needs_torsion_rebar"):
            continue
        side_lbl = str(tor.get("side_rebar_label") or "")
        n_sd, d_sd = _extract_n_diam(side_lbl, 2, 12)
        span_mm_t = int(round(float(br.get("span_m", 4.0) or 4.0) * 1000))
        _add(
            "Dầm",
            f"{br.get('beam_id', 'DC')} ({br.get('story_name', '')})",
            f"Thép giá sườn xoắn ({n_sd}Ø{d_sd})",
            d_sd,
            "U_HOOK_2",
            {"a": span_mm_t + 300, "b": 150, "c": 150},
            n_sd,
            1,
            br.get("rebar_source", "🤖 Mặc định"),
            g_main,
        )

    # --- BỔ SUNG: Cấu kiện phụ (Lanh tô & Bể ngầm BTCT) ---
    for aux in (results.aux_results or []):
        kind = aux.get("kind")
        if kind == "lintel":
            lt_id = str(aux.get("lintel_id", "LT-1"))
            lt_b = int(aux.get("b_mm", 200) or 200)
            lt_h = int(aux.get("h_mm", 200) or 200)
            clear_l_m = float(aux.get("clear_span_m", 0.0) or 0.0)
            if clear_l_m > 0.0:
                lt_L = int(round((clear_l_m + (0.50 if clear_l_m >= 2.0 else 0.40)) * 1000))
            else:
                lt_L = int(round(float(aux.get("calc_span_m", 1.6) or 1.6) * 1000)) + 200
            n_lb, d_lb = _extract_n_diam(str(aux.get("bot_rebar", "")), 2, 12)
            n_lt, d_lt = _extract_n_diam(str(aux.get("top_rebar", "")), 2, 10)
            sd_l, sp_l, _ = parse_stirrup_label(str(aux.get("stirrup", "")), 6, 150, 150)
            n_lin_bbs = max(1, info.num_stories - 1) * 4
            _add("Cấu kiện phụ", f"Lanh tô {lt_id} ({lt_b}×{lt_h})", f"Thép dưới lanh tô ({n_lb}Ø{d_lb})", d_lb, "U_HOOK_2", {"a": lt_L, "b": 100, "c": 100}, n_lb, n_lin_bbs, "🤖 Mặc định", g_main)
            _add("Cấu kiện phụ", f"Lanh tô {lt_id} ({lt_b}×{lt_h})", f"Thép trên lanh tô ({n_lt}Ø{d_lt})", d_lt, "U_HOOK_2", {"a": lt_L, "b": 100, "c": 100}, n_lt, n_lin_bbs, "🤖 Mặc định", g_main)
            _add("Cấu kiện phụ", f"Lanh tô {lt_id} ({lt_b}×{lt_h})", f"Thép đai lanh tô (Ø{sd_l}a{sp_l})", sd_l, "STIRRUP_135", {"a": max(80, lt_b - 40), "b": max(80, lt_h - 40)}, int(math.ceil(lt_L / max(80, sp_l))) + 1, n_lin_bbs, "🤖 Mặc định", g_stir)
        elif kind == "tank":
            tk_name = str(aux.get("tank_type", "Bể ngầm BTCT"))
            tL = int(round(float(aux.get("inner_L_m", 2.6) or 2.6) * 1000))
            tB = int(round(float(aux.get("inner_B_m", 1.6) or 1.6) * 1000))
            tH = int(round(float(aux.get("inner_H_m", 1.6) or 1.6) * 1000))
            wt = int(aux.get("wall_thick_mm", 200) or 200)
            perim = 2 * (tL + tB + 2 * wt)
            d_w, s_w = 10, 150
            m_w = re.search(r"Ø(\d+)a(\d+)", str(aux.get("wall_rebar_label", "")))
            if m_w:
                d_w, s_w = int(m_w.group(1)), int(m_w.group(2))
            d_b, s_b = parse_mesh_label(str(aux.get("bottom_rebar_label", "")), d_w, s_w)
            d_t, s_t = parse_mesh_label(str(aux.get("top_rebar_label", "")), d_b, s_b)
            n_h_w = int(math.ceil(tH / max(80, s_w))) + 1
            _add("Cấu kiện phụ", tk_name, f"Thép đứng thành bể 2 lớp (Ø{d_w}a{s_w})", d_w, "U_HOOK_2", {"a": tH + 400, "b": 250, "c": 250}, int(math.ceil(perim / max(80, s_w))) * 2, 1, "🤖 Mặc định", g_slab)
            _add("Cấu kiện phụ", tk_name, f"Thép ngang thành dài L 2 lớp (Ø{d_w}a{s_w})", d_w, "U_HOOK_2", {"a": tL + 2 * wt, "b": 200, "c": 200}, n_h_w * 4, 1, "🤖 Mặc định", g_slab)
            _add("Cấu kiện phụ", tk_name, f"Thép ngang thành ngắn B 2 lớp (Ø{d_w}a{s_w})", d_w, "U_HOOK_2", {"a": tB + 2 * wt, "b": 200, "c": 200}, n_h_w * 4, 1, "🤖 Mặc định", g_slab)
            _add("Cấu kiện phụ", tk_name, f"Thép đáy bể phương dài L 2 lớp (Ø{d_b}a{s_b})", d_b, "U_HOOK_2", {"a": tL + 2 * wt, "b": 150, "c": 150}, (int(math.ceil((tB + 2 * wt) / max(80, s_b))) + 1) * 2, 1, "🤖 Mặc định", g_slab)
            _add("Cấu kiện phụ", tk_name, f"Thép đáy bể phương ngắn B 2 lớp (Ø{d_b}a{s_b})", d_b, "U_HOOK_2", {"a": tB + 2 * wt, "b": 150, "c": 150}, (int(math.ceil((tL + 2 * wt) / max(80, s_b))) + 1) * 2, 1, "🤖 Mặc định", g_slab)
            _add("Cấu kiện phụ", tk_name, f"Thép nắp bể phương dài L 2 lớp (Ø{d_t}a{s_t})", d_t, "U_HOOK_2", {"a": tL + 2 * wt, "b": 120, "c": 120}, (int(math.ceil((tB + 2 * wt) / max(80, s_t))) + 1) * 2, 1, "🤖 Mặc định", g_slab)
            _add("Cấu kiện phụ", tk_name, f"Thép nắp bể phương ngắn B 2 lớp (Ø{d_t}a{s_t})", d_t, "U_HOOK_2", {"a": tB + 2 * wt, "b": 120, "c": 120}, (int(math.ceil((tL + 2 * wt) / max(80, s_t))) + 1) * 2, 1, "🤖 Mặc định", g_slab)
        elif kind == "elevator":
            ev_name = f"Thang máy {aux.get('capacity_kg', 450)}kg"
            w_mm = int(round(float(aux.get("shaft_w_m", 1.6) or 1.6) * 1000))
            l_mm = int(round(float(aux.get("shaft_l_m", 1.6) or 1.6) * 1000))
            pit_mm = int(round(float(aux.get("pit_depth_m", 1.4) or 1.4) * 1000))
            h_sh_mm = int(round(float(aux.get("total_shaft_height_m", 10.0) or 10.0) * 1000))
            pw_mm = int(aux.get("pit_wall_mm", 200) or 200)
            dw_p, sw_p = parse_mesh_label(str(aux.get("pit_wall_rebar_label", "")), 10, 150)
            db_p, sb_p = parse_mesh_label(str(aux.get("pit_slab_rebar_label", "")), 12, 150)
            perim_mm = 2 * (w_mm + l_mm + 2 * pw_mm)
            _add("Cấu kiện phụ", f"{ev_name} - Hố pit", f"Thép đứng vách hố pit 2 lớp (Ø{dw_p}a{sw_p})", dw_p, "U_HOOK_2", {"a": pit_mm + 350, "b": 250, "c": 250}, int(math.ceil(perim_mm / max(80, sw_p))) * 2, 1, "🤖 Mặc định", g_slab)
            _add("Cấu kiện phụ", f"{ev_name} - Hố pit", f"Thép ngang vách hố pit 2 lớp (Ø{dw_p}a{sw_p})", dw_p, "U_HOOK_2", {"a": w_mm + 2 * pw_mm, "b": 200, "c": 200}, (int(math.ceil(pit_mm / max(80, sw_p))) + 1) * 4, 2, "🤖 Mặc định", g_slab)
            _add("Cấu kiện phụ", f"{ev_name} - Hố pit", f"Thép đáy hố pit 2 phương 2 lớp (Ø{db_p}a{sb_p})", db_p, "U_HOOK_2", {"a": max(w_mm, l_mm) + 2 * pw_mm, "b": 180, "c": 180}, (int(math.ceil(min(w_mm, l_mm) / max(80, sb_p))) + 1) * 4, 1, "🤖 Mặc định", g_slab)
            if aux.get("shaft_type") == "vach_btct":
                dv_s, sv_s = parse_mesh_label(str(aux.get("shaft_wall_rebar_v", "")), 10, 150)
                _add("Cấu kiện phụ", f"{ev_name} - Vách giếng", f"Thép đứng vách giếng thang 2 lớp (Ø{dv_s}a{sv_s})", dv_s, "STRAIGHT", {"a": _with_lap_40d(h_sh_mm + 400, dv_s)}, int(math.ceil((perim_mm * 0.80) / max(80, sv_s))) * 2, 1, "🤖 Mặc định", g_slab)
                _add("Cấu kiện phụ", f"{ev_name} - Vách giếng", f"Thép ngang vách giếng thang 2 lớp (Ø{dv_s}a{sv_s})", dv_s, "U_HOOK_2", {"a": w_mm + 200, "b": 150, "c": 150}, (int(math.ceil(h_sh_mm / max(80, sv_s))) + 1) * 4, 2, "🤖 Mặc định", g_slab)
            else:
                nc_e, dc_e = _extract_n_diam(str(aux.get("shaft_col_rebar", "4Ø16")), 4, 16)
                col_sz = int(aux.get("col_size_mm", 200) or 200)
                n_ties = int(aux.get("shaft_tie_beam_levels", 6) or 6)
                _add("Cấu kiện phụ", f"{ev_name} - Khung giếng", f"Thép dọc 4 cột góc giếng thang ({nc_e}Ø{dc_e})", dc_e, "L_BEND", {"a": _with_lap_40d(h_sh_mm + 600, dc_e), "b": 300}, nc_e, 4, "🤖 Mặc định", g_main)
                _add("Cấu kiện phụ", f"{ev_name} - Khung giếng", "Thép đai 4 cột góc giếng thang (Ø8a150)", 8, "STIRRUP_135", {"a": max(100, col_sz - 50), "b": max(100, col_sz - 50)}, int(math.ceil(h_sh_mm / 150.0)) + 1, 4, "🤖 Mặc định", g_stir)
                _add("Cấu kiện phụ", f"{ev_name} - Khung giếng", f"Thép dọc dầm giằng ray ({n_ties} tầng giằng, 4Ø14)", 14, "U_HOOK_2", {"a": w_mm + 300, "b": 150, "c": 150}, 4, n_ties * 4, "🤖 Mặc định", g_main)
                _add("Cấu kiện phụ", f"{ev_name} - Khung giếng", "Thép đai dầm giằng ray (Ø8a150)", 8, "STIRRUP_135", {"a": max(100, col_sz - 50), "b": 150}, int(math.ceil(perim_mm / 150.0)) + 1, n_ties, "🤖 Mặc định", g_stir)
            oh_L_mm = int(round((float(aux.get("overhead_beam_span_m", 1.8) or 1.8) + 0.4) * 1000))
            n_ot, d_ot = _extract_n_diam(str(aux.get("overhead_beam_top", "")), 2, 16)
            n_ob, d_ob = _extract_n_diam(str(aux.get("overhead_beam_bot", "")), 2, 16)
            sd_oh, sp_oh, _ = parse_stirrup_label(str(aux.get("overhead_beam_stirrup", "")), 8, 150, 150)
            _add("Cấu kiện phụ", f"{ev_name} - Dầm đỉnh", f"Thép dọc trên dầm đỉnh ({n_ot}Ø{d_ot})", d_ot, "U_HOOK_2", {"a": oh_L_mm, "b": 220, "c": 220}, n_ot, 2, "🤖 Mặc định", g_main)
            _add("Cấu kiện phụ", f"{ev_name} - Dầm đỉnh", f"Thép dọc dưới dầm đỉnh ({n_ob}Ø{d_ob})", d_ob, "U_HOOK_2", {"a": oh_L_mm, "b": 220, "c": 220}, n_ob, 2, "🤖 Mặc định", g_main)
            _add("Cấu kiện phụ", f"{ev_name} - Dầm đỉnh", f"Thép đai dầm đỉnh (Ø{sd_oh}a{sp_oh})", sd_oh, "STIRRUP_135", {"a": 150, "b": 300}, int(math.ceil(oh_L_mm / max(80, sp_oh))) + 1, 2, "🤖 Mặc định", g_stir)
            _add("Cấu kiện phụ", f"{ev_name} - Dầm đỉnh", "Móc treo palăng chữ U (Ø16)", 16, "U_HOOK_2", {"a": 450, "b": 380, "c": 380}, 2, 1, "🤖 Mặc định", g_main)
        elif kind == "basement":
            bm_name = str(aux.get("mode_label", "Tầng hầm BTCT"))
            bw_mm = int(round(float(aux.get("plan_W_m", info.grid.total_width_m) or info.grid.total_width_m) * 1000))
            bl_mm = int(round(float(aux.get("plan_L_m", info.grid.total_length_m) or info.grid.total_length_m) * 1000))
            bh_mm = int(round(float(aux.get("clear_height_m", 2.4) or 2.4) * 1000))
            tw_b_mm = int(aux.get("wall_thick_mm", 250) or 250)
            tb_b_mm = int(aux.get("bottom_slab_mm", 300) or 300)
            perim_b_mm = 2 * (bw_mm + bl_mm)
            dw_o, sw_o = parse_mesh_label(str(aux.get("wall_rebar_v_outer", "")), 12, 150)
            dw_i, sw_i = parse_mesh_label(str(aux.get("wall_rebar_v_inner", "")), 12, 150)
            dh_w, sh_w = parse_mesh_label(str(aux.get("wall_rebar_h", "")), 10, 180)
            ds_b, ss_b = parse_mesh_label(str(aux.get("slab_rebar_label", "")), 12, 150)
            _add("Phần Móng", f"{bm_name} - Vách chắn", f"Thép đứng mặt ngoài vách hầm (Ø{dw_o}a{sw_o})", dw_o, "U_HOOK_2", {"a": bh_mm + tb_b_mm, "b": 350, "c": 350}, int(math.ceil(perim_b_mm / max(80, sw_o))) + 4, 1, "🤖 Thiết kế Bước 4", g_main)
            _add("Phần Móng", f"{bm_name} - Vách chắn", f"Thép đứng mặt trong vách hầm (Ø{dw_i}a{sw_i})", dw_i, "U_HOOK_2", {"a": bh_mm + tb_b_mm, "b": 300, "c": 300}, int(math.ceil(perim_b_mm / max(80, sw_i))) + 4, 1, "🤖 Thiết kế Bước 4", g_main)
            _add("Phần Móng", f"{bm_name} - Vách chắn", f"Thép ngang vách hầm cạnh W 2 lớp (Ø{dh_w}a{sh_w})", dh_w, "U_HOOK_2", {"a": _with_lap_40d(bw_mm + 2 * tw_b_mm, dh_w), "b": 250, "c": 250}, (int(math.ceil(bh_mm / max(80, sh_w))) + 1) * 2, 2, "🤖 Thiết kế Bước 4", g_slab)
            _add("Phần Móng", f"{bm_name} - Vách chắn", f"Thép ngang vách hầm cạnh L 2 lớp (Ø{dh_w}a{sh_w})", dh_w, "U_HOOK_2", {"a": _with_lap_40d(bl_mm + 2 * tw_b_mm, dh_w), "b": 250, "c": 250}, (int(math.ceil(bh_mm / max(80, sh_w))) + 1) * 2, 2, "🤖 Thiết kế Bước 4", g_slab)
            _add("Phần Móng", f"{bm_name} - Bản đáy", f"Thép bản đáy phương W 2 lớp (Ø{ds_b}a{ss_b})", ds_b, "U_HOOK_2", {"a": _with_lap_40d(bw_mm + 2 * tw_b_mm, ds_b), "b": 220, "c": 220}, (int(math.ceil(bl_mm / max(80, ss_b))) + 1) * 2, 1, "🤖 Thiết kế Bước 4", g_main)
            _add("Phần Móng", f"{bm_name} - Bản đáy", f"Thép bản đáy phương L 2 lớp (Ø{ds_b}a{ss_b})", ds_b, "U_HOOK_2", {"a": _with_lap_40d(bl_mm + 2 * tw_b_mm, ds_b), "b": 220, "c": 220}, (int(math.ceil(bw_mm / max(80, ss_b))) + 1) * 2, 1, "🤖 Thiết kế Bước 4", g_main)
            if aux.get("has_ramp"):
                rL_mm = int(round(float(aux.get("ramp_length_m", 5.5) or 5.5) * 1000))
                rW_mm = int(round(float(aux.get("ramp_width_m", 2.8) or 2.8) * 1000))
                dr_b, sr_b = parse_mesh_label(str(aux.get("ramp_rebar_label", "")), 12, 150)
                _add("Phần Móng", f"{bm_name} - Ram dốc", f"Thép dọc ram dốc 2 lớp (Ø{dr_b}a{sr_b})", dr_b, "U_HOOK_2", {"a": rL_mm + 400, "b": 200, "c": 200}, (int(math.ceil(rW_mm / max(80, sr_b))) + 1) * 2, 1, "🤖 Thiết kế Bước 4", g_slab)
                _add("Phần Móng", f"{bm_name} - Ram dốc", f"Thép ngang ram dốc 2 lớp (Ø{dr_b}a{sr_b})", dr_b, "U_HOOK_2", {"a": rW_mm + 200, "b": 150, "c": 150}, (int(math.ceil(rL_mm / max(80, sr_b))) + 1) * 2, 1, "🤖 Thiết kế Bước 4", g_slab)
        elif kind == "transfer_beam":
            cid_t = str(aux.get("col_id", "CC-1"))
            tbm_lbl = str(aux.get("transfer_beam_label", "Dầm chuyển"))
            h_pc_mm = int(round(float(aux.get("total_col_height_m", 6.8) or 6.8) * 1000))
            cb_t = int(aux.get("col_b_mm", 200) or 200)
            ch_t = int(aux.get("col_h_mm", 300) or 300)
            bb_t = int(aux.get("beam_b_mm", 250) or 250)
            bh_t = int(aux.get("beam_h_mm", 500) or 500)
            nc_t, dc_t = _extract_n_diam(str(aux.get("col_rebar_label", "4Ø16")), 4, 16)
            _add("Cấu kiện phụ", f"Cột cấy {cid_t} ({cb_t}×{ch_t})", f"Thép dọc cột cấy neo dầm chuyển ({nc_t}Ø{dc_t})", dc_t, "L_BEND", {"a": _with_lap_40d(h_pc_mm + bh_t, dc_t), "b": 350}, nc_t, 1, "🤖 Thiết kế Bước 4", g_main)
            _add("Cấu kiện phụ", f"Cột cấy {cid_t} ({cb_t}×{ch_t})", "Thép đai cột cấy (Ø8a150)", 8, "STIRRUP_135", {"a": max(100, cb_t - 50), "b": max(100, ch_t - 50)}, int(math.ceil(h_pc_mm / 150.0)) + 2, 1, "🤖 Thiết kế Bước 4", g_stir)
            d_hg = int(aux.get("hanger_stirrup_diam_mm", 10) or 10)
            n_hg = int(aux.get("hanger_stirrup_count", 8) or 8)
            sp_hg = int(aux.get("hanger_stirrup_spacing_mm", 75) or 75)
            _add("Cấu kiện phụ", f"Dầm chuyển {tbm_lbl} - Nút {cid_t}", f"Cốt đai treo chống giật đứt (Ø{d_hg}a{sp_hg})", d_hg, "STIRRUP_135", {"a": max(120, bb_t - 50), "b": max(180, bh_t - 50)}, n_hg, 1, "🤖 Thiết kế Bước 4", g_stir)
            if aux.get("needs_bentup_bars") and int(aux.get("bentup_bar_count", 0) or 0) > 0:
                nb_v = int(aux["bentup_bar_count"])
                db_v = int(aux.get("bentup_bar_diam_mm", 16) or 16)
                _add("Cấu kiện phụ", f"Dầm chuyển {tbm_lbl} - Nút {cid_t}", f"Cốt vai bò xiên 45° gia cường ({nb_v}Ø{db_v})", db_v, "U_HOOK_2", {"a": ch_t + 2 * bh_t, "b": 400, "c": 400}, nb_v, 1, "🤖 Thiết kế Bước 4", g_main)

    return items


def plot_cutting_patterns_chart(
    patterns: List[Dict[str, Any]],
    diameter_label: str,
    stock_len_m: float = STANDARD_BAR_LENGTH_M,
    reusable_min_m: float = 1.0,
    max_patterns: int = 18,
    dark_bg: bool = False,
) -> go.Figure:
    """Vẽ sơ đồ trực quan các đoạn cắt trên cây thép chuẩn 11.7m cho từng tổ hợp cắt."""
    shown = [p for p in patterns if p.get("Đường kính") == diameter_label][:max_patterns]
    bg_col = "#0d1512" if dark_bg else "#ffffff"
    txt_col = "#e2e8f0" if dark_bg else "#0f172a"
    palette = ["#2563eb", "#16a34a", "#0891b2", "#9333ea", "#ea580c", "#0d9488", "#4f46e5", "#ca8a04"]

    fig = go.Figure()
    if not shown:
        fig.update_layout(height=220, paper_bgcolor=bg_col, plot_bgcolor=bg_col)
        return fig

    y_labels = [f"{p['Tổ hợp cắt']} ({p['Số cây 11.7m']} cây)" for p in shown][::-1]
    ordered = shown[::-1]
    max_cuts = max(len(p.get("_cuts_raw", [])) for p in ordered)

    for slot_i in range(max_cuts):
        xs, texts, hovers = [], [], []
        for p in ordered:
            cuts = p.get("_cuts_raw", [])
            if slot_i < len(cuts):
                mk, ln = cuts[slot_i]
                xs.append(ln)
                texts.append(f"{mk}<br>{ln:.2f}m" if ln >= 1.1 else f"{ln:.2f}")
                hovers.append(f"<b>{p['Tổ hợp cắt']}</b> ({p['Số cây 11.7m']} cây)<br>Thanh {mk}: {ln:.3f} m")
            else:
                xs.append(0.0)
                texts.append("")
                hovers.append("")
        fig.add_trace(
            go.Bar(
                y=y_labels,
                x=xs,
                orientation="h",
                name=f"Đoạn cắt {slot_i + 1}",
                text=texts,
                textposition="inside",
                insidetextanchor="middle",
                textfont=dict(size=10, color="#ffffff"),
                marker=dict(color=palette[slot_i % len(palette)], line=dict(color=bg_col, width=1.2)),
                hovertext=hovers,
                hoverinfo="text",
                showlegend=False,
            )
        )

    # Phần dư cuối cây (màu vàng = đề-xê tái dùng, màu đỏ nhạt = phế liệu vụn)
    rem_xs, rem_texts, rem_colors, rem_hovers = [], [], [], []
    for p in ordered:
        rem = float(p.get("_rem_m", 0.0))
        rem_xs.append(rem)
        rem_texts.append(f"Dư {rem:.2f}m" if rem >= 0.45 else (f"{rem:.2f}" if rem >= 0.15 else ""))
        is_reus = rem >= reusable_min_m
        rem_colors.append("#eab308" if is_reus else "#ef4444")
        rem_hovers.append(
            f"<b>{p['Tổ hợp cắt']}</b><br>Phần dư: {rem:.3f} m "
            f"({'♻️ Đề-xê tái dùng' if is_reus else '🗑️ Phế liệu vụn'})"
        )

    fig.add_trace(
        go.Bar(
            y=y_labels,
            x=rem_xs,
            orientation="h",
            name="Phần dư (Vàng: Đề-xê | Đỏ: Vụn)",
            text=rem_texts,
            textposition="inside",
            insidetextanchor="middle",
            textfont=dict(size=10, color="#0f172a"),
            marker=dict(color=rem_colors, line=dict(color=bg_col, width=1.2)),
            hovertext=rem_hovers,
            hoverinfo="text",
            showlegend=True,
        )
    )

    fig.add_vline(x=stock_len_m, line_dash="dash", line_color="#94a3b8", line_width=1.4)
    fig.update_layout(
        barmode="stack",
        title=dict(
            text=f"Sơ đồ Detail cắt thép {diameter_label} trên cây chuẩn {stock_len_m:.1f}m (hiển thị {len(shown)} tổ hợp lớn nhất)",
            font=dict(size=13, color=txt_col),
        ),
        xaxis=dict(
            title="Chiều dài cây thép (m)",
            range=[0, stock_len_m + 0.3],
            color=txt_col,
            gridcolor="rgba(148,163,184,0.22)",
        ),
        yaxis=dict(color=txt_col),
        paper_bgcolor=bg_col,
        plot_bgcolor=bg_col,
        height=max(270, 38 * len(shown) + 95),
        margin=dict(l=16, r=16, t=44, b=36),
        legend=dict(orientation="h", yanchor="bottom", y=-0.22, xanchor="center", x=0.5, font=dict(color=txt_col, size=11)),
    )
    return fig


def export_bbs_cutting_excel_bytes(
    info: ProjectInfo,
    items: List[RebarMarkItem],
    cutting_result: Optional[Dict[str, Any]] = None,
) -> bytes:
    """Xuất file Excel (.xlsx) gồm 3 sheet: 1. Bảng BBS theo số hiệu, 2. Tổng hợp đường kính, 3. Detail cắt thép 11.7m."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    cut = cutting_result or optimize_rebar_cutting(items)
    wb = Workbook()

    hdr_fill = PatternFill("solid", fgColor="0D5C2F")
    sub_fill = PatternFill("solid", fgColor="E6F4EC")
    hdr_font = Font(name="Times New Roman", size=11, bold=True, color="FFFFFF")
    title_font = Font(name="Times New Roman", size=13, bold=True, color="0D5C2F")
    body_font = Font(name="Times New Roman", size=10)
    bold_font = Font(name="Times New Roman", size=10, bold=True)
    thin = Side(border_style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    def _style_sheet(ws, title: str, headers: List[str], rows_data: List[List[Any]], sum_cols: List[int]) -> None:
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
        ws.cell(1, 1, title).font = title_font
        ws.cell(2, 1, f"Công trình: {info.project_name} | Địa điểm: {info.location} | Bê tông: {info.materials.concrete_grade}").font = Font(name="Times New Roman", size=10, italic=True)

        hdr_row = 4
        for ci, h in enumerate(headers, start=1):
            c = ws.cell(hdr_row, ci, h)
            c.font = hdr_font
            c.fill = hdr_fill
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border = border
        ws.row_dimensions[hdr_row].height = 26

        cur_r = hdr_row + 1
        for r_vals in rows_data:
            for ci, val in enumerate(r_vals, start=1):
                c = ws.cell(cur_r, ci, val)
                c.font = body_font
                c.border = border
                c.alignment = Alignment(
                    horizontal="right" if isinstance(val, (int, float)) else "left",
                    vertical="center",
                    wrap_text=True,
                )
            cur_r += 1

        if rows_data and sum_cols:
            ws.cell(cur_r, 1, "TỔNG CỘNG").font = bold_font
            for ci in range(1, len(headers) + 1):
                c = ws.cell(cur_r, ci)
                c.fill = sub_fill
                c.border = border
                if ci in sum_cols:
                    col_l = get_column_letter(ci)
                    c.value = f"=SUM({col_l}{hdr_row + 1}:{col_l}{cur_r - 1})"
                    c.font = bold_font
                    c.alignment = Alignment(horizontal="right", vertical="center")

        ws.freeze_panes = f"A{hdr_row + 1}"
        for ci, h in enumerate(headers, start=1):
            max_len = max([len(str(h))] + [len(str(r[ci - 1])) for r in rows_data[:60]]) if rows_data else len(str(h))
            ws.column_dimensions[get_column_letter(ci)].width = min(44, max(12, max_len + 3))

    # Sheet 1: BBS chi tiết theo từng số hiệu
    ws1 = wb.active
    ws1.title = "1_ThongKe_SoHieu_BBS"
    h1 = [
        "Số hiệu",
        "Nhóm CK",
        "Cấu kiện",
        "Vị trí",
        "Hình dạng",
        "Kích thước đoạn (mm)",
        "Đường kính",
        "Mác thép",
        "L 1 thanh (m)",
        "SL/1CK",
        "Số CK",
        "Tổng thanh",
        "Tổng dài (m)",
        "TL riêng (kg/m)",
        "Tổng KL (kg)",
        "Nguồn thép",
    ]
    r1 = []
    for it in items:
        if it.total_bars <= 0:
            continue
        dims_str = " | ".join(f"{k}={v}" for k, v in it.dims_mm.items())
        r1.append(
            [
                it.mark,
                it.component_group,
                it.element_name,
                it.position_note,
                it.shape_code,
                dims_str,
                f"Ø{it.diameter_mm}",
                it.steel_grade,
                it.bar_length_m,
                it.bars_per_element,
                it.element_count,
                it.total_bars,
                it.total_length_m,
                it.unit_weight_kg_m,
                it.total_weight_kg,
                it.source_tag,
            ]
        )
    _style_sheet(ws1, "BẢNG THỐNG KÊ CHI TIẾT CỐT THÉP THEO SỐ HIỆU (BBS)", h1, r1, sum_cols=[12, 13, 15])

    # Sheet 2: Tổng hợp đặt hàng theo đường kính & cắt 11.7m
    ws2 = wb.create_sheet("2_TongHop_DatHang")
    h2 = [
        "Đường kính",
        "Quy cách",
        "Số cây 11.7m cần mua",
        "Tổng dài TK (m)",
        "KL thiết kế (kg)",
        "KL cần mua (kg)",
        "Đề-xê tái dùng (kg)",
        "Phế liệu cắt (kg)",
        "Hao hụt tổng (%)",
    ]
    r2 = [[row[col] for col in h2] for row in cut.get("summary_rows", [])]
    _style_sheet(ws2, "TỔNG HỢP ĐẶT HÀNG CỐT THÉP & HAO HỤT CẮT CÂY 11.7M", h2, r2, sum_cols=[3, 4, 5, 6, 7, 8])

    # Sheet 3: Detail tổ hợp cắt thép thi công 11.7m
    ws3 = wb.create_sheet("3_Detail_CatThep_11.7m")
    h3 = [
        "Đường kính",
        "Tổ hợp cắt",
        "Số cây 11.7m",
        "Chi tiết cắt trên 1 cây 11.7m",
        "Dài hữu ích / cây (m)",
        "Phần dư / cây (m)",
        "Phân loại dư",
        "Tỷ lệ dư (%)",
    ]
    r3 = [[row[col] for col in h3] for row in cut.get("cutting_patterns", [])]
    _style_sheet(ws3, f"BẢNG DETAIL TỔ HỢP CẮT THÉP THI CÔNG (CÂY CHUẨN {cut['stock_len_m']:.1f}M)", h3, r3, sum_cols=[3])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
