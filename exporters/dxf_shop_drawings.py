"""Bản vẽ triển khai thi công chuyên sâu AutoCAD (.dxf): Hình dáng uốn BBS, Trụ Cột liên tầng từ Móng lên Mái & Tờ chi tiết KC-DM."""

from __future__ import annotations

import io
from typing import Any, Dict, List, Optional, Tuple

import ezdxf
from ezdxf.enums import TextEntityAlignment

from core.design.continuous_beam_design import group_beam_lines
from core.rebar_bbs_generator import generate_project_bbs_items
from exporters.dxf_primitives import (
    _add_dim_v,
    _add_label,
    _add_level_symbol_dxf,
    _add_rect,
    _cad_text,
    _draw_beam_elevation_dxf,
    _draw_beam_section_dxf,
    _setup_layers,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


def draw_rebar_shape_mini_dxf(
    msp,
    x0: float,
    y_mid: float,
    box_w: float,
    box_h: float,
    shape_code: str,
) -> None:
    """Vẽ ký hiệu hình dáng uốn thanh thép chuẩn BBS ngay trong ô bảng thống kê CAD."""
    sc = str(shape_code or "STRAIGHT").upper()
    pad_x = box_w * 0.14
    xa, xb = x0 + pad_x, x0 + box_w - pad_x
    hh = box_h * 0.28

    if "STIRRUP" in sc:
        rx0, rx1 = x0 + box_w * 0.30, x0 + box_w * 0.70
        ry0, ry1 = y_mid - hh, y_mid + hh
        _add_rect(msp, rx0, ry0, rx1, ry1, "STIRRUP")
        # Móc 135° góc trên phải
        msp.add_line((rx1, ry1), (rx1 - hh * 0.65, ry1 - hh * 0.65), dxfattribs={"layer": "STIRRUP"})
    elif "U_HOOK" in sc or "U_BAR" in sc or "CAP" in sc:
        pts = [(xa, y_mid - hh), (xa, y_mid + hh * 0.65), (xb, y_mid + hh * 0.65), (xb, y_mid - hh)]
        msp.add_lwpolyline(pts, dxfattribs={"layer": "REBAR"})
    elif "L_HOOK" in sc or "L_BAR" in sc:
        pts = [(xa, y_mid + hh), (xa, y_mid - hh * 0.65), (xb, y_mid - hh * 0.65)]
        msp.add_lwpolyline(pts, dxfattribs={"layer": "REBAR"})
    elif "BENT" in sc or "Z" in sc:
        xm1 = xa + (xb - xa) * 0.30
        xm2 = xa + (xb - xa) * 0.70
        pts = [(xa, y_mid + hh), (xm1, y_mid + hh), (xm2, y_mid - hh), (xb, y_mid - hh)]
        msp.add_lwpolyline(pts, dxfattribs={"layer": "REBAR_EXTRA"})
    else:
        msp.add_line((xa, y_mid), (xb, y_mid), dxfattribs={"layer": "REBAR"})


def draw_continuous_column_stack_dxf(
    msp,
    ox: float,
    oy: float,
    info: ProjectInfo,
    results: ProjectResults,
    col_axis_label: str = "",
) -> Tuple[float, float, float]:
    """
    Vẽ Chi tiết Trụ Cột liên tầng từ Đỉnh Móng → Cổ cột → Tầng 1 → ... → Mái:
    - Thể hiện cao độ từng tầng, chiều dày dầm sàn giao nút, giật cấp tiết diện cột.
    - Đánh dấu rõ vùng rải đai dày H/6 2 đầu cột, đai trong nút khung & vùng nối chồng thép l_lap=40d giữa thân cột.
    Trả về (right_x, y_min, y_max).
    """
    info.ensure_story_layouts()
    stories = info.stories or []
    n_st = len(stories)
    if n_st == 0:
        return ox + 1200.0, oy, oy + 2000.0

    # Chọn cột trục chịu lực lớn nhất ở Tầng 1 làm trục cột liên tầng điển hình
    col_res = results.column_results or []
    if not col_axis_label and col_res:
        gov_c = max(col_res, key=lambda c: float(c.get("As_total_prov_mm2", 0.0) or 0.0))
        raw_id = str(gov_c.get("col_id", "C1"))
        col_axis_label = raw_id.split("-T")[0] if "-T" in raw_id else raw_id
    axis_tag = col_axis_label or "C-DIEN-HINH"

    # Tra tiết diện & thép từng tầng cho trục cột
    st_specs: List[Dict[str, Any]] = []
    for idx, st in enumerate(stories):
        st_cols = [c for c in col_res if str(c.get("story_name", "")) == st.name]
        matched = next((c for c in st_cols if str(c.get("col_id", "")).startswith(axis_tag)), None)
        if matched is None and st_cols:
            matched = max(st_cols, key=lambda c: float(c.get("As_total_prov_mm2", 0.0) or 0.0))
        if matched is not None:
            st_specs.append(
                {
                    "story_name": st.name,
                    "height_m": float(st.height_m),
                    "b_mm": int(matched.get("b_mm", 220) or 220),
                    "h_mm": int(matched.get("h_mm", 300) or 300),
                    "rebar_count": int(matched.get("rebar_count", 4) or 4),
                    "rebar_diam_mm": int(matched.get("rebar_diam_mm", 16) or 16),
                    "stirrup_label": _cad_text(str(matched.get("stirrup_label", "D8a100/200"))),
                }
            )
        else:
            st_specs.append(
                {
                    "story_name": st.name,
                    "height_m": float(st.height_m),
                    "b_mm": int(info.preliminary.col_b_mm or 200),
                    "h_mm": int(info.preliminary.col_h_mm or 300),
                    "rebar_count": 4,
                    "rebar_diam_mm": 16,
                    "stirrup_label": "D8a100/200",
                }
            )

    w_scale = 2.0  # Phóng ngang 2x cho thân cột dễ đọc thép & đai
    h_scale = 0.55  # Thu gọn dọc để cột 4–6 tầng vừa gọn khung A3
    cx_mid = ox + 1100.0

    # 1. Đế móng & Cổ cột cốt âm -> ±0.000
    fnd_h = 420.0
    neck_real_mm = float(getattr(info.soil, "foundation_neck_height_m", 1.0) or 1.0) * 1000.0
    neck_draw_h = max(450.0, neck_real_mm * h_scale)
    base_w = max(440.0, st_specs[0]["h_mm"] * w_scale)

    _add_rect(msp, cx_mid - 750.0, oy, cx_mid + 750.0, oy + fnd_h, "FOUND")
    _add_rect(msp, cx_mid - base_w * 0.5, oy + fnd_h, cx_mid + base_w * 0.5, oy + fnd_h + neck_draw_h, "CONCRETE")
    # Thép chờ cổ cột bẻ chân vịt trong đế móng
    x_bar_l = cx_mid - base_w * 0.5 + 55.0
    x_bar_r = cx_mid + base_w * 0.5 - 55.0
    msp.add_lwpolyline([(x_bar_l - 220.0, oy + 90.0), (x_bar_l, oy + 90.0), (x_bar_l, oy + fnd_h + neck_draw_h + 450.0)], dxfattribs={"layer": "REBAR"})
    msp.add_lwpolyline([(x_bar_r + 220.0, oy + 90.0), (x_bar_r, oy + 90.0), (x_bar_r, oy + fnd_h + neck_draw_h + 450.0)], dxfattribs={"layer": "REBAR"})

    y_cur = oy + fnd_h + neck_draw_h
    _add_level_symbol_dxf(msp, cx_mid - 980.0, y_cur, "+-0.000", size=115.0)

    elev_m = 0.0
    beam_h_draw = 220.0
    for idx, sp in enumerate(st_specs):
        h_real_mm = sp["height_m"] * 1000.0
        h_draw = max(1100.0, h_real_mm * h_scale)
        cw = max(360.0, sp["h_mm"] * w_scale)
        x0_c, x1_c = cx_mid - cw * 0.5, cx_mid + cw * 0.5

        # Thân cột tầng idx & đầu dầm giao nút trên đỉnh tầng
        _add_rect(msp, x0_c, y_cur, x1_c, y_cur + h_draw, "CONCRETE")
        _add_rect(msp, x0_c - 320.0, y_cur + h_draw - beam_h_draw, x0_c, y_cur + h_draw, "BEAM")
        _add_rect(msp, x1_c, y_cur + h_draw - beam_h_draw, x1_c + 320.0, y_cur + h_draw, "BEAM")

        # Thép dọc + đánh dấu vùng nối chồng l_lap = 40d ở khoảng giữa cột (ngoài vùng khớp dẻo H/6)
        bl, br = x0_c + 55.0, x1_c - 55.0
        msp.add_line((bl, y_cur), (bl, y_cur + h_draw), dxfattribs={"layer": "REBAR"})
        msp.add_line((br, y_cur), (br, y_cur + h_draw), dxfattribs={"layer": "REBAR"})

        lap_mm = int(40 * sp["rebar_diam_mm"])
        y_lap0 = y_cur + 0.36 * h_draw
        y_lap1 = y_cur + 0.60 * h_draw
        msp.add_line((bl + 22.0, y_lap0), (bl + 22.0, y_lap1), dxfattribs={"layer": "REBAR_EXTRA"})
        msp.add_line((br - 22.0, y_lap0), (br - 22.0, y_lap1), dxfattribs={"layer": "REBAR_EXTRA"})

        # Rải đai dày H/6 2 đầu + trong nút khung, đai thưa ở giữa
        z_dense = h_draw / 5.5
        yc = y_cur + 45.0
        while yc <= y_cur + h_draw - 30.0:
            msp.add_line((bl, yc), (br, yc), dxfattribs={"layer": "STIRRUP"})
            in_dense = (yc < y_cur + z_dense) or (yc > y_cur + h_draw - z_dense - beam_h_draw)
            yc += 70.0 if in_dense else 140.0

        elev_m += sp["height_m"]
        _add_level_symbol_dxf(msp, cx_mid - 980.0, y_cur + h_draw, f"+{elev_m:.3f}", size=115.0)
        _add_dim_v(
            msp,
            y_cur,
            y_cur + h_draw,
            cx_mid + 680.0,
            x1_c + 320.0,
            tick=45.0,
            txt_h=105.0,
            value_override=str(int(round(h_real_mm))),
        )
        _add_label(
            msp,
            f"{_cad_text(sp['story_name'])}: {sp['b_mm']}x{sp['h_mm']} | {sp['rebar_count']}D{sp['rebar_diam_mm']} | Dai {sp['stirrup_label']} | NOI l_lap={lap_mm}mm",
            cx_mid + 960.0,
            y_cur + 0.5 * h_draw,
            height=95.0,
            layer="TEXT",
            align=TextEntityAlignment.MIDDLE_LEFT,
        )
        y_cur += h_draw

    # Neo thép dọc đỉnh cột bẻ mỏ 90° vào dầm mái
    top_cw = max(360.0, st_specs[-1]["h_mm"] * w_scale)
    msp.add_line((cx_mid - top_cw * 0.5 + 55.0, y_cur - 45.0), (cx_mid - top_cw * 0.5 - 240.0, y_cur - 45.0), dxfattribs={"layer": "REBAR"})
    msp.add_line((cx_mid + top_cw * 0.5 - 55.0, y_cur - 45.0), (cx_mid + top_cw * 0.5 + 240.0, y_cur - 45.0), dxfattribs={"layer": "REBAR"})

    _add_label(
        msp,
        f"CHI TIET COT LIEN TANG TU MONG DEN MAI - TRUC {axis_tag} (NOI NGOAI NUT H/6)",
        cx_mid + 450.0,
        oy - 380.0,
        height=145.0,
        layer="TITLE",
    )
    return cx_mid + 4300.0, oy - 650.0, y_cur + 650.0


def build_beam_column_detail_sheet_dxf_bytes(
    info: ProjectInfo,
    results: ProjectResults,
    boq_settings: Optional[Any] = None,
    sheet_code: str = "KC-DM",
    paper_size: str = "A3",
) -> bytes:
    """
    Xuất tờ bản vẽ triển khai chi tiết thi công KC-DM (.dxf):
    - Mặt cắt dọc tuyến Dầm liên tục (thép chạy suốt, cắt mũ gối L/3, tăng cường nhịp, 3 ký hiệu 1-1/2-2/3-3)
    - 3 Mặt cắt ngang Dầm (1-1 Gối biên, 2-2 Giữa nhịp, 3-3 Gối giữa/phải) với dim kích thước thật b x h
    - Chi tiết Trụ Cột liên tầng từ Móng lên Mái (vùng đai dày H/6 & vùng nối l_lap=40d)
    - Bảng Thống kê Cốt thép BBS kèm hình dáng uốn & Khung tên Nguyễn Gia chuẩn A3/A2.
    """
    from exporters.dxf_sheets import _draw_bbs_detail_table_dxf, _draw_title_block_dxf

    info.ensure_story_layouts()
    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.MM
    _setup_layers(doc)
    msp = doc.modelspace()

    beam_lines = group_beam_lines(info, results.beam_results) if results.beam_results else []
    cont_lines = [ln for ln in beam_lines if ln["is_continuous"]]
    if cont_lines:
        chosen_line = max(cont_lines, key=lambda ln: (ln["n_spans"], ln["total_length_m"]))
        line_spans = chosen_line["spans"]
        elev_title = f"1. MAT CAT DOC DAM LIEN TUC ({chosen_line['n_spans']} NHIP) - {chosen_line['axis_name']} ({chosen_line['story_name']})"
    elif results.beam_results:
        line_spans = [max(results.beam_results, key=lambda x: x["top_left"].get("As_prov_mm2", 0.0))]
        elev_title = f"1. MAT CAT DOC DAM DIEN HINH - {line_spans[0]['beam_id']}"
    else:
        line_spans = [
            {
                "beam_id": "DC-1",
                "b_mm": 200,
                "h_mm": 400,
                "span_m": 4.5,
                "top_left": {"main_count": 2, "main_diam_mm": 18, "add_count": 2, "add_diam_mm": 16},
                "bot_mid": {"main_count": 2, "main_diam_mm": 18, "add_count": 1, "add_diam_mm": 16},
                "top_right": {"main_count": 2, "main_diam_mm": 18, "add_count": 2, "add_diam_mm": 16},
                "shear": {"label": "D8a100/200"},
            }
        ]
        elev_title = "1. MAT CAT DOC DAM DIEN HINH - DC-1"

    bm0 = line_spans[0]
    stir_b = _cad_text(str(bm0["shear"]["label"]))

    elev_rx = _draw_beam_elevation_dxf(msp, ox=0.0, oy=5200.0, line_spans=line_spans, title=elev_title)

    # 3 Mặt cắt ngang 1-1 / 2-2 / 3-3
    sec_y = 1100.0
    _draw_beam_section_dxf(
        msp, ox=200.0, oy=sec_y,
        title=f"MC 1-1 GOI BIEN {bm0['beam_id']}",
        b_mm=int(bm0["b_mm"]), h_mm=int(bm0["h_mm"]),
        top_n=int(bm0["top_left"]["main_count"]), top_d=int(bm0["top_left"]["main_diam_mm"]),
        top_add_n=int(bm0["top_left"]["add_count"]), top_add_d=int(bm0["top_left"]["add_diam_mm"]),
        bot_n=int(bm0["bot_mid"]["main_count"]), bot_d=int(bm0["bot_mid"]["main_diam_mm"]),
        bot_add_n=0, bot_add_d=0, stirrup_label=stir_b,
    )
    _draw_beam_section_dxf(
        msp, ox=2600.0, oy=sec_y,
        title=f"MC 2-2 GIUA NHIP {bm0['beam_id']}",
        b_mm=int(bm0["b_mm"]), h_mm=int(bm0["h_mm"]),
        top_n=int(bm0["top_left"]["main_count"]), top_d=int(bm0["top_left"]["main_diam_mm"]),
        top_add_n=0, top_add_d=0,
        bot_n=int(bm0["bot_mid"]["main_count"]), bot_d=int(bm0["bot_mid"]["main_diam_mm"]),
        bot_add_n=int(bm0["bot_mid"]["add_count"]), bot_add_d=int(bm0["bot_mid"]["add_diam_mm"]),
        stirrup_label=stir_b,
    )
    tr_z = bm0.get("top_right", bm0["top_left"])
    _draw_beam_section_dxf(
        msp, ox=5000.0, oy=sec_y,
        title=f"MC 3-3 GOI GIUA/PHAI {bm0['beam_id']}",
        b_mm=int(bm0["b_mm"]), h_mm=int(bm0["h_mm"]),
        top_n=int(tr_z["main_count"]), top_d=int(tr_z["main_diam_mm"]),
        top_add_n=int(tr_z["add_count"]), top_add_d=int(tr_z["add_diam_mm"]),
        bot_n=int(bm0["bot_mid"]["main_count"]), bot_d=int(bm0["bot_mid"]["main_diam_mm"]),
        bot_add_n=0, bot_add_d=0, stirrup_label=stir_b,
    )

    # Trụ Cột liên tầng từ Móng đến Mái đặt bên phải cụm Dầm
    col_ox = max(elev_rx + 1800.0, 8200.0)
    col_rx, col_ymin, col_ymax = draw_continuous_column_stack_dxf(msp, ox=col_ox, oy=600.0, info=info, results=results)

    # Bảng BBS rút gọn kèm hình dáng uốn đặt dưới 3 mặt cắt Dầm
    bbs_items = (
        generate_project_bbs_items(
            info, results,
            tie_beam_b_mm=int(boq_settings.tie_beam_b_mm),
            tie_beam_h_mm=int(boq_settings.tie_beam_h_mm),
            tie_beam_d_mm=int(boq_settings.tie_beam_rebar_diam_mm),
            num_lintels_per_floor=int(getattr(boq_settings, "num_lintels_per_floor", 4) or 4),
        )
        if boq_settings is not None
        else generate_project_bbs_items(info, results)
    )
    bbs_rx, bbs_by = 0.0, -400.0
    if bbs_items:
        # Ưu tiên lọc các số hiệu Dầm & Cột cho tờ KC-DM
        dm_bbs = [it for it in bbs_items if any(k in str(getattr(it, "element_name", "")).lower() for k in ("dầm", "cột", "dc", "dd", "c1"))] or bbs_items
        bbs_rx, bbs_by = _draw_bbs_detail_table_dxf(msp, ox=0.0, oy=-450.0, bbs_items=dm_bbs, max_rows=18)

    x_min = -1400.0
    x_max = max(col_rx + 1000.0, bbs_rx + 1200.0)
    y_min = min(col_ymin - 1800.0, bbs_by - 2500.0)
    y_max = max(col_ymax + 800.0, 8200.0)

    _draw_title_block_dxf(
        msp,
        x_min, y_min, x_max, y_max,
        info,
        sheet_code=sheet_code,
        sheet_title="CHI TIET DAM LIEN TUC & COT LIEN TANG",
        paper_size=paper_size,
        scale_label="1:25 / 1:50",
    )

    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue().encode("utf-8")


def build_rebar_cutting_diagram_dxf_bytes(
    info: ProjectInfo,
    bbs_items: List[Any],
    cut_res: Optional[Dict[str, Any]] = None,
    sheet_code: str = "KC-CAT",
    paper_size: str = "A3",
    max_patterns: int = 24,
) -> bytes:
    """
    Xuất tờ bản vẽ AutoCAD (.dxf) Sơ đồ cắt thép cây 11.7m trực quan cho tổ sắt công trường:
    - Vẽ đúng tỷ lệ chiều dài cây thép thương mại (11700 mm) chia từng đoạn cắt kèm số hiệu & chiều dài.
    - Tách màu Layer rõ ràng: Đoạn hữu ích (REBAR), Đề-xê tái dùng >=1.0m (REBAR_EXTRA), Phế liệu vụn (HATCH).
    """
    from core.rebar_bbs_cutting import optimize_rebar_cutting
    from exporters.dxf_sheets import _draw_title_block_dxf

    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.MM
    _setup_layers(doc)
    msp = doc.modelspace()

    c_res = cut_res if isinstance(cut_res, dict) and cut_res.get("cutting_patterns") is not None else optimize_rebar_cutting(bbs_items or [])
    patterns = list(c_res.get("cutting_patterns") or [])[:max_patterns]
    stock_len_m = float(c_res.get("stock_len_m", 11.7) or 11.7)
    stock_mm = stock_len_m * 1000.0
    tots = c_res.get("totals") or {}

    ox, top_y = 2200.0, 0.0
    bar_h = 340.0
    row_step = 760.0

    _add_label(
        msp,
        f"SO DO CAT THEP CAY {stock_len_m:.1f}M CHO TO SAT CONG TRUONG (TONG MUA: {float(tots.get('purchase_kg', 0.0)):,.1f} KG | HAO HUT: {float(tots.get('overall_waste_pct', 0.0)):.2f}%)",
        ox + stock_mm * 0.5,
        top_y + 720.0,
        height=220.0,
        layer="TITLE",
    )
    _add_label(
        msp,
        "CHU THICH: [DO = DOAN CAT HUU ICH]  |  [CAM = DE-XE TAI DUNG >= 1.0M]  |  [XAM = PHE LIEU VUN]",
        ox + stock_mm * 0.5,
        top_y + 380.0,
        height=130.0,
        layer="TEXT",
    )

    cur_y = top_y
    if not patterns:
        _add_label(msp, "CHUA CO THANH THEP CAY (>= D10) DE LAP SO DO CAT 11.7M.", ox + stock_mm * 0.5, cur_y - 400.0, height=160.0, layer="TEXT")
        cur_y -= 900.0
    else:
        for pat in patterns:
            diam_lbl = _cad_text(str(pat.get("Đường kính", "D16")))
            pat_code = _cad_text(str(pat.get("Tổ hợp cắt", "P1")))
            qty_st = int(pat.get("Số cây 11.7m", 1) or 1)
            rem_m = float(pat.get("_rem_m", pat.get("Phần dư / cây (m)", 0.0)) or 0.0)
            cuts_raw = list(pat.get("_cuts_raw") or [])

            # Nhãn bên trái thanh 11.7m
            _add_label(
                msp,
                f"{pat_code} ({diam_lbl}) x {qty_st} CAY",
                ox - 240.0,
                cur_y - bar_h * 0.5,
                height=130.0,
                layer="TITLE",
                align=TextEntityAlignment.MIDDLE_RIGHT,
            )
            # Khung bao cây 11.7m
            _add_rect(msp, ox, cur_y - bar_h, ox + stock_mm, cur_y, "TITLEBLOCK")

            cur_x = ox
            for mk, seg_m in cuts_raw:
                seg_mm = max(80.0, min(stock_mm - (cur_x - ox), float(seg_m) * 1000.0))
                _add_rect(msp, cur_x, cur_y - bar_h, cur_x + seg_mm, cur_y, "REBAR")
                lbl_seg = f"{_cad_text(str(mk))} ({float(seg_m):.2f}m)"
                if seg_mm >= 950.0:
                    _add_label(msp, lbl_seg, cur_x + seg_mm * 0.5, cur_y - bar_h * 0.5, height=110.0, layer="TEXT")
                else:
                    _add_label(msp, f"{float(seg_m):.2f}", cur_x + seg_mm * 0.5, cur_y - bar_h * 0.5, height=90.0, layer="TEXT")
                cur_x += seg_mm

            rem_mm = max(0.0, ox + stock_mm - cur_x)
            if rem_mm > 30.0:
                is_reus = rem_m >= 1.0 - 1e-6
                rem_layer = "REBAR_EXTRA" if is_reus else "HATCH"
                _add_rect(msp, cur_x, cur_y - bar_h, ox + stock_mm, cur_y, rem_layer)
                msp.add_line((cur_x, cur_y - bar_h), (ox + stock_mm, cur_y), dxfattribs={"layer": rem_layer})
                if rem_mm >= 550.0:
                    tag_r = f"DU {rem_m:.2f}m"
                    _add_label(msp, tag_r, cur_x + rem_mm * 0.5, cur_y - bar_h * 0.5, height=95.0, layer=rem_layer)

            # Tóm tắt bên phải thanh 11.7m
            _add_label(
                msp,
                f"HUU ICH: {stock_len_m - rem_m:.2f}m | DU: {rem_m:.2f}m ({'TAI DUNG' if rem_m >= 1.0 else 'VUN'})",
                ox + stock_mm + 220.0,
                cur_y - bar_h * 0.5,
                height=105.0,
                layer="TEXT",
                align=TextEntityAlignment.MIDDLE_LEFT,
            )
            cur_y -= row_step

    x_min = -1200.0
    x_max = ox + stock_mm + 4600.0
    y_min = cur_y - 2400.0
    y_max = top_y + 1350.0

    _draw_title_block_dxf(
        msp,
        x_min, y_min, x_max, y_max,
        info,
        sheet_code=sheet_code,
        sheet_title="SO DO CAT THEP CAY 11.7M (CUTTING DIAGRAM)",
        paper_size=paper_size,
        scale_label="1:50",
    )

    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue().encode("utf-8")
