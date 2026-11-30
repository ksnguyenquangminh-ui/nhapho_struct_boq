"""
Sinh Bảng thống kê chi tiết Cốt thép theo từng Số hiệu (SH1, SH2...) đồng bộ toàn công trình:
- Ưu tiên lấy đúng cốt thép người dùng tự chọn ở Bước 4; cấu kiện nào chưa chọn thì lấy theo mặc định hệ thống.
- Xuất file Excel riêng gồm 3 sheet: Thống kê Số hiệu (BBS), Tổng hợp đặt hàng & Detail Cắt thép 11.7m.
"""

import io
import math
from typing import Any, Dict, List, Tuple

import pandas as pd

from core.design.rebar_user_check import parse_bars_label, parse_mesh_label, parse_stirrup_label
from core.rebar_bbs_cutting import (
    RebarMarkItem,
    build_bbs_table_rows,
    calc_developed_length_mm,
    optimize_rebar_cutting,
    summarize_bbs_by_diameter,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


def _rebar_grade_for_diam(info: ProjectInfo, d_mm: int, role: str = "main") -> str:
    if role == "stirrup" or d_mm <= 8:
        return info.materials.stirrup_rebar_grade
    if role == "slab":
        return info.materials.slab_rebar_grade
    return info.materials.main_rebar_grade


def build_project_rebar_bbs(info: ProjectInfo, results: ProjectResults) -> List[RebarMarkItem]:
    """
    Tạo danh sách toàn bộ thanh thép chi tiết theo số hiệu (SH1, SH2...) cho 5 nhóm cấu kiện:
    1. Móng | 2. Cột | 3. Dầm | 4. Bản sàn | 5. Cầu thang.
    """
    items: List[RebarMarkItem] = []
    sh_idx = 1

    def _add(
        group: str,
        elem: str,
        pos: str,
        diam: int,
        shape: str,
        dims: Dict[str, int],
        bars_per_el: int,
        el_cnt: int = 1,
        src_tag: str = "Mặc định",
        role: str = "main",
    ) -> None:
        nonlocal sh_idx
        if bars_per_el <= 0 or el_cnt <= 0 or diam <= 0:
            return
        l_mm = calc_developed_length_mm(shape, dims, diam)
        items.append(
            RebarMarkItem(
                mark=f"SH{sh_idx}",
                component_group=group,
                element_name=elem,
                position_note=pos,
                diameter_mm=int(diam),
                shape_code=shape,
                dims_mm={k: int(v) for k, v in dims.items()},
                bar_length_mm=int(l_mm),
                bars_per_element=int(bars_per_el),
                element_count=int(el_cnt),
                source_tag=src_tag,
                steel_grade=_rebar_grade_for_diam(info, int(diam), role),
            )
        )
        sh_idx += 1

    # ==========================================================================
    # 1. MÓNG (Móng đơn / Móng băng / Đài cọc ép)
    # ==========================================================================
    fnd_list = results.foundation_results or []
    if not fnd_list:
        # Dự phòng từ Tab 1 nếu người dùng chưa bấm chạy Bước 4
        n_cols = len(info.grid.x_labels) * len(info.grid.y_labels)
        fnd_list = [
            {
                "foundation_id": "M-DIEN-HINH",
                "foundation_type": info.soil.foundation_type,
                "axis_id": f"{n_cols} vị trí",
                "L_m": 1.6,
                "B_m": 1.4,
                "H_m": 0.55,
                "rebar_x_label": "Ø12a150",
                "rebar_y_label": "Ø12a150",
                "extra_beam_rebar": "Trên 3Ø18 | Dưới 3Ø18 | Đai Ø8a150" if info.soil.foundation_type == "Móng băng" else "",
                "rebar_source": "Mặc định",
                "_cnt_override": len(info.grid.x_labels) if info.soil.foundation_type == "Móng băng" else n_cols,
            }
        ]

    for f in fnd_list:
        src_t = str(f.get("rebar_source", "Mặc định"))
        el_cnt = int(f.get("_cnt_override", 1))
        fid = str(f.get("foundation_id", "M1"))
        ftype = str(f.get("foundation_type", info.soil.foundation_type))
        L_mm = int(round(float(f.get("L_m", 1.5) or 1.5) * 1000))
        B_mm = int(round(float(f.get("B_m", 1.4) or 1.4) * 1000))
        H_mm = int(round(float(f.get("H_m", 0.5) or 0.5) * 1000))
        hook_f = max(150, min(350, H_mm - 120))

        dx, sx = parse_mesh_label(f.get("rebar_x_label", "Ø12a150"), 12, 150)
        dy, sy = parse_mesh_label(f.get("rebar_y_label", "Ø12a150"), 12, 150)

        nx_bars = max(2, int(math.floor(max(200, L_mm - 100) / max(80, sx))) + 1)
        ny_bars = max(2, int(math.floor(max(200, B_mm - 100) / max(80, sy))) + 1)

        _add("Móng", f"{fid} ({ftype})", "Thép đáy phương B (X)", dx, "U_HOOK_2", {"a": max(300, B_mm - 100), "b": hook_f, "c": hook_f}, nx_bars, el_cnt, src_t, "main")
        _add("Móng", f"{fid} ({ftype})", "Thép đáy phương L (Y)", dy, "U_HOOK_2", {"a": max(300, L_mm - 100), "b": hook_f, "c": hook_f}, ny_bars, el_cnt, src_t, "main")

        # Dầm móng băng nếu có
        extra_bm = str(f.get("extra_beam_rebar", "") or "")
        if ftype == "Móng băng" and extra_bm:
            parts = extra_bm.split("|")
            nt, dt, _, _ = parse_bars_label(parts[0] if len(parts) > 0 else "3Ø18", 3, 18)
            nb, db, _, _ = parse_bars_label(parts[1] if len(parts) > 1 else "3Ø18", 3, 18)
            dw, sw1, _ = parse_stirrup_label(parts[2] if len(parts) > 2 else "Ø8a150", 8, 150, 150)
            _add("Móng", f"{fid} (Dầm móng)", "Thép dọc trên dầm móng", dt, "U_TOP_CAP", {"a": L_mm - 100, "b": 350, "c": 350}, nt, el_cnt, src_t, "main")
            _add("Móng", f"{fid} (Dầm móng)", "Thép dọc dưới dầm móng", db, "U_HOOK_2", {"a": L_mm - 100, "b": 350, "c": 350}, nb, el_cnt, src_t, "main")
            n_st_mb = max(4, int(math.ceil(L_mm / max(100, sw1))))
            _add("Móng", f"{fid} (Dầm móng)", "Thép đai dầm móng", dw, "STIRRUP_135", {"a": 240, "b": max(350, H_mm - 80)}, n_st_mb, el_cnt, src_t, "stirrup")

    # ==========================================================================
    # 2. CỘT KHUNG
    # ==========================================================================
    col_list = results.column_results or []
    for c in col_list:
        src_t = str(c.get("rebar_source", "Mặc định"))
        cid = f"{c.get('col_id', 'C1')} ({c.get('story_name', '')})"
        b_mm = int(c.get("b_mm", 200))
        h_mm = int(c.get("h_mm", 300))
        H_mm = int(round(float(c.get("height_m", 3.4) or 3.4) * 1000))
        n_bar = int(c.get("rebar_count", 4) or 4)
        d_bar = int(c.get("rebar_diam_mm", 16) or 16)
        lap_mm = max(400, 40 * d_bar)

        _add("Cột", cid, "Thép dọc chủ cột (kể nối chồng 40d)", d_bar, "STRAIGHT", {"a": H_mm + lap_mm}, n_bar, 1, src_t, "main")

        dw, s1, s2 = parse_stirrup_label(c.get("stirrup_label", "Ø8a100/200"), 8, 100, 200)
        l_thick = min(H_mm // 3, max(500, H_mm // 6, h_mm))
        l_mid = max(0, H_mm - 2 * l_thick)
        n_st_col = max(4, int(math.ceil(2 * l_thick / max(75, s1))) + int(math.ceil(l_mid / max(100, s2))))
        _add("Cột", cid, f"Đai kín cột Ø{dw}a{s1}/{s2}", dw, "STIRRUP_135", {"a": max(120, b_mm - 50), "b": max(120, h_mm - 50)}, n_st_col, 1, src_t, "stirrup")
        if n_bar >= 6:
            _add("Cột", cid, "Đai C giằng thanh giữa", dw, "C_LINK_135", {"a": max(120, min(b_mm, h_mm) - 50)}, n_st_col, 1, src_t, "stirrup")

    # ==========================================================================
    # 3. DẦM KHUNG (DC + DD + DP)
    # ==========================================================================
    beam_list = results.beam_results or []
    for bm in beam_list:
        src_t = str(bm.get("rebar_source", "Mặc định"))
        bid = f"{bm.get('beam_id', 'D1')} ({bm.get('story_name', '')})"
        b_mm = int(bm.get("b_mm", 200))
        h_mm = int(bm.get("h_mm", 400))
        L_mm = int(round(float(bm.get("span_m", 4.0) or 4.0) * 1000))
        hook_b = max(250, min(h_mm - 60, 20 * int(bm["top_left"].get("main_diam_mm", 16))))

        tl = bm["top_left"]
        tr = bm["top_right"]
        md = bm["bot_mid"]

        n_top_run = max(int(tl.get("main_count", 2)), int(tr.get("main_count", 2)))
        d_top_run = max(int(tl.get("main_diam_mm", 16)), int(tr.get("main_diam_mm", 16)))
        _add("Dầm", bid, "Thép trên chạy suốt (neo 2 đầu)", d_top_run, "U_TOP_CAP", {"a": L_mm + 300, "b": hook_b, "c": hook_b}, n_top_run, 1, src_t, "main")

        n_add_l, d_add_l = int(tl.get("add_count", 0)), int(tl.get("add_diam_mm", 0))
        if n_add_l > 0 and d_add_l > 0:
            l_cut = max(900, int(round(L_mm / 3.0)))
            _add("Dầm", bid, "Thép tăng cường gối trái (L/3)", d_add_l, "L_HOOK_1", {"a": l_cut + 200, "b": hook_b}, n_add_l, 1, src_t, "main")

        n_add_r, d_add_r = int(tr.get("add_count", 0)), int(tr.get("add_diam_mm", 0))
        if n_add_r > 0 and d_add_r > 0:
            l_cut = max(900, int(round(L_mm / 3.0)))
            _add("Dầm", bid, "Thép tăng cường gối phải (L/3)", d_add_r, "L_HOOK_1", {"a": l_cut + 200, "b": hook_b}, n_add_r, 1, src_t, "main")

        n_bot_run, d_bot_run = int(md.get("main_count", 2)), int(md.get("main_diam_mm", 16))
        _add("Dầm", bid, "Thép dưới chạy suốt", d_bot_run, "U_HOOK_2", {"a": L_mm + 300, "b": max(200, hook_b - 50), "c": max(200, hook_b - 50)}, n_bot_run, 1, src_t, "main")

        n_add_m, d_add_m = int(md.get("add_count", 0)), int(md.get("add_diam_mm", 0))
        if n_add_m > 0 and d_add_m > 0:
            l_mid_cut = max(1200, int(round(0.8 * L_mm)))
            _add("Dầm", bid, "Thép tăng cường bụng nhịp (0.8L)", d_add_m, "STRAIGHT", {"a": l_mid_cut}, n_add_m, 1, src_t, "main")

        dw, s1, s2 = parse_stirrup_label(bm.get("shear", {}).get("label", "Ø8a100/200"), 8, 100, 200)
        l_end = int(round(L_mm / 4.0))
        n_st_bm = max(6, int(math.ceil(2 * l_end / max(75, s1))) + int(math.ceil(max(0, L_mm - 2 * l_end) / max(100, s2))))
        _add("Dầm", bid, f"Thép đai dầm Ø{dw}a{s1}/{s2}", dw, "STIRRUP_135", {"a": max(120, b_mm - 50), "b": max(150, h_mm - 50)}, n_st_bm, 1, src_t, "stirrup")

    # ==========================================================================
    # 4. BẢN SÀN BTCT
    # ==========================================================================
    slab_list = results.slab_results or []
    for sl in slab_list:
        src_t = str(sl.get("rebar_source", "Mặc định"))
        sid = f"{sl.get('full_panel_id', sl.get('panel_id', 'S1'))} ({sl.get('story_name', '')})"
        lx_mm = int(round(float(sl.get("lx_m", 4.0) or 4.0) * 1000))
        ly_mm = int(round(float(sl.get("ly_m", 4.0) or 4.0) * 1000))
        l_short, l_long = min(lx_mm, ly_mm), max(lx_mm, ly_mm)
        h_s = int(sl.get("thickness_mm", 120))
        hk_s = max(60, h_s - 35)

        d_bs, s_bs = parse_mesh_label(sl.get("bot_short", {}).get("label", "Ø10a150"), 10, 150)
        d_bl, s_bl = parse_mesh_label(sl.get("bot_long", {}).get("label", "Ø10a200"), 10, 200)
        d_ts, s_ts = parse_mesh_label(sl.get("top_short", {}).get("label", "Ø10a150"), 10, 150)
        d_tl, s_tl = parse_mesh_label(sl.get("top_long", {}).get("label", "Ø10a200"), 10, 200)

        n_bs = max(2, int(math.ceil(l_long / max(80, s_bs))) + 1)
        n_bl = max(2, int(math.ceil(l_short / max(80, s_bl))) + 1)
        _add("Sàn", sid, "Thép dưới lớp 1 (phương ngắn)", d_bs, "U_HOOK_2", {"a": l_short + 200, "b": hk_s, "c": hk_s}, n_bs, 1, src_t, "slab")
        _add("Sàn", sid, "Thép dưới lớp 2 (phương dài)", d_bl, "U_HOOK_2", {"a": l_long + 200, "b": hk_s, "c": hk_s}, n_bl, 1, src_t, "slab")

        l_cap_s = max(900, int(round(0.25 * l_short)) + 250)
        l_cap_l = max(900, int(round(0.25 * l_long)) + 250)
        n_ts = max(2, int(math.ceil(l_long / max(80, s_ts))) + 1)
        n_tl = max(2, int(math.ceil(l_short / max(80, s_tl))) + 1)
        _add("Sàn", sid, "Thép mũ gối phương ngắn (2 biên)", d_ts, "U_TOP_CAP", {"a": l_cap_s, "b": hk_s, "c": hk_s}, n_ts, 2, src_t, "slab")
        _add("Sàn", sid, "Thép mũ gối phương dài (2 biên)", d_tl, "U_TOP_CAP", {"a": l_cap_l, "b": hk_s, "c": hk_s}, n_tl, 2, src_t, "slab")

    # ==========================================================================
    # 5. CẦU THANG BỘ 2 VẾ
    # ==========================================================================
    for st_r in (results.stair_results or []):
        src_t = str(st_r.get("rebar_source", "Mặc định"))
        st_id = f"Cầu thang ({st_r.get('story_range', 'Điển hình')})"
        fw_mm = int(round(float(st_r.get("flight_width_m", info.stairwell.flight_width_m) or 1.1) * 1000))
        lw_mm = int(round(float(st_r.get("landing_width_m", info.stairwell.landing_width_m) or 1.2) * 1000))
        span_mm = int(round(float(st_r.get("calc_span_m", 3.6) or 3.6) * 1000))
        slope_rad = math.radians(float(st_r.get("slope_deg", 32.0) or 32.0))
        inclined_mm = int(round(max(1500, (span_mm - lw_mm) / max(0.5, math.cos(slope_rad)))))
        n_flights = max(2, (info.num_stories - 1) * 2)

        d_mb, s_mb = parse_mesh_label(st_r.get("main_bot_label", "Ø10a150"), 10, 150)
        d_ts, s_ts = parse_mesh_label(st_r.get("top_sup_label", "Ø10a150"), 10, 150)
        d_ds, s_ds = parse_mesh_label(st_r.get("dist_rebar_label", "Ø8a200"), 8, 200)

        n_main_f = max(4, int(math.ceil(fw_mm / max(80, s_mb))) + 1)
        _add("Cầu thang", st_id, "Thép chịu lực dưới bản thang (tách góc lõm)", d_mb, "STAIR_Z", {"a": lw_mm, "b": inclined_mm, "c": 700}, n_main_f, n_flights, src_t, "slab")
        _add("Cầu thang", st_id, "Thép mũ gối trên bản thang", d_ts, "U_TOP_CAP", {"a": max(1000, int(0.3 * span_mm)), "b": 90, "c": 90}, n_main_f, n_flights * 2, src_t, "slab")
        n_dist_f = max(6, int(math.ceil((inclined_mm + lw_mm) / max(100, s_ds))) + 1)
        _add("Cầu thang", st_id, "Thép phân bố ngang vế thang", d_ds, "STRAIGHT", {"a": max(700, fw_mm - 50)}, n_dist_f, n_flights * 2, src_t, "stirrup")

    return items


def export_bbs_and_cutting_excel_bytes(
    info: ProjectInfo,
    bbs_items: List[RebarMarkItem],
    cut_report: Dict[str, Any],
) -> bytes:
    """Xuất file Excel gồm 3 sheet: 1. ThongKe_SoHieu_BBS | 2. TongHop_DatMua | 3. Detail_CatThep_11m7."""
    buf = io.BytesIO()
    bbs_rows = []
    for it in bbs_items:
        dims_txt = ", ".join(f"{k}={v}" for k, v in it.dims_mm.items() if v > 0)
        bbs_rows.append(
            {
                "Số hiệu": it.mark,
                "Nhóm CK": it.component_group,
                "Cấu kiện": it.element_name,
                "Vị trí": it.position_note,
                "Hình dáng": it.shape_code,
                "Kích thước đoạn (mm)": dims_txt,
                "Đường kính": f"Ø{it.diameter_mm}",
                "Mác thép": it.steel_grade,
                "L 1 thanh (m)": it.bar_length_m,
                "SL / 1 CK": it.bars_per_element,
                "Số CK": it.element_count,
                "Tổng thanh": it.total_bars,
                "Tổng dài (m)": it.total_length_m,
                "TL riêng (kg/m)": it.unit_weight_kg_m,
                "Tổng KL (kg)": it.total_weight_kg,
                "Nguồn chọn": it.source_tag,
            }
        )

    pat_rows = [
        {k: v for k, v in p.items() if not k.startswith("_")}
        for p in cut_report.get("cutting_patterns", [])
    ]

    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        pd.DataFrame(bbs_rows).to_excel(writer, index=False, sheet_name="ThongKe_SoHieu_BBS")
        pd.DataFrame(cut_report.get("summary_rows", [])).to_excel(writer, index=False, sheet_name="TongHop_DatMua")
        pd.DataFrame(pat_rows).to_excel(writer, index=False, sheet_name="Detail_CatThep_11m7")

    return buf.getvalue()
