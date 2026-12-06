"""Bộ dựng tờ bản vẽ AutoCAD (.dxf) chuẩn thi công Việt Nam cho Chi tiết Dầm (1.pdf, 2.pdf) & Cột (c.pdf).

Sử dụng 100% lõi exporters/cad_standards.py (Tahoma Unicode, 12 Layer, DimStyle _ARCHTICK, 6 Block,
Collision Engine, Paper Space Layouts A3) và tầng SSOT core/cad/detailing_specs.py.
"""

from __future__ import annotations

import io
import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ezdxf.enums import TextEntityAlignment

from core.cad.detailing_specs import (
    BeamCutSectionSpec,
    BeamDetailingSpec,
    BeamRowSegment,
    ColumnSectionSpec,
    ColumnStorySheetSpec,
    build_beam_detailing_spec,
    build_column_story_sheet_spec,
    split_beam_spec_into_rows,
)
from core.design.continuous_beam_design import group_beam_lines
from exporters.cad_standards import (
    A3SheetManager,
    SheetSlot,
    add_dim_chain,
    add_filled_dot,
    add_linear_dim,
    add_rebar_leader,
    add_rect,
    add_solid_rect,
    add_text,
    create_standard_dxf_doc,
    insert_axis_bubble,
    insert_breakline,
    insert_elevation_mark,
    insert_section_cut_mark,
    paper_h,
    recommend_plan_scale,
    resolve_vertical_label_collisions,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults

logger = logging.getLogger(__name__)


# ==============================================================================
# 1. VẼ MẶT CẮT NGANG DẦM MC 1-1..n-n (TỶ LỆ 1/25 CHUẨN 1.pdf / 2.pdf)
# ==============================================================================
def draw_beam_cross_section_dxf(
    doc: Any,
    msp: Any,
    ox: float,
    oy: float,
    cut: BeamCutSectionSpec,
    scale: int = 25,
) -> Tuple[float, float]:
    """Vẽ 1 mặt cắt ngang dầm chuẩn 1.pdf/2.pdf tại góc dưới trái (ox, oy) đúng kích thước thật (mm)."""
    sc = int(scale)
    bw = float(cut.b_mm)
    bh = float(cut.h_mm)
    cov_s = 25.0 + 4.0

    # 1. Bao bê tông cắt (nét cắt đậm KC_NET_CAT) & đai kín + móc 135°
    add_rect(msp, ox, oy, ox + bw, oy + bh, layer="KC_NET_CAT")
    add_rect(msp, ox + cov_s, oy + cov_s, ox + bw - cov_s, oy + bh - cov_s, layer="KC_THEP_DAI")
    msp.add_line(
        (ox + bw - cov_s, oy + bh - cov_s),
        (ox + bw - cov_s - 35.0, oy + bh - cov_s - 35.0),
        dxfattribs={"layer": "KC_THEP_DAI"},
    )

    # 2. Chấm tròn đặc các thanh thép dọc (đúng tọa độ SSOT từ detailing_specs)
    for dot in cut.bars:
        add_filled_dot(
            msp,
            ox + dot.x_mm,
            oy + dot.y_mm,
            radius=max(7.0, float(dot.diam_mm) * 0.55),
            layer="KC_THEP_CHU",
            color=1,
        )

    # 3. Cao độ mặt dầm (+3.950) & Dim b x h (_ARCHTICK)
    insert_elevation_mark(msp, ox - 45.0, oy + bh, f"+{cut.elevation_m:.3f}", float(sc))
    add_linear_dim(
        doc, msp, (ox, oy), (ox + bw, oy),
        base=(ox + bw * 0.5, oy - 130.0), scale=sc, angle=0.0,
    )
    add_linear_dim(
        doc, msp, (ox, oy), (ox, oy + bh),
        base=(ox - 135.0, oy + bh * 0.5), scale=sc, angle=90.0,
    )

    # 4. Cụm leader chỉ thép bên phải (dùng Collision Engine chống đè chữ tuyệt đối)
    leaders: List[Tuple[float, float, str, str]] = []
    y_top1 = oy + bh - 37.0
    y_top2 = oy + bh - 82.0
    y_bot1 = oy + 37.0
    y_bot2 = oy + 82.0

    if cut.top_add_count > 0 and cut.top_in_one_layer:
        leaders.append((y_top1, ox + bw - 35.0, f"{cut.top_main_mark}", f"{cut.top_main_count}Ø{cut.top_main_diam} + {cut.top_add_count}Ø{cut.top_add_diam} ({cut.top_add_mark})"))
    else:
        leaders.append((y_top1, ox + bw - 35.0, cut.top_main_mark, f"{cut.top_main_count}Ø{cut.top_main_diam}"))
        if cut.top_add_count > 0:
            leaders.append((y_top2, ox + bw - 35.0, cut.top_add_mark, f"{cut.top_add_count}Ø{cut.top_add_diam}"))

    if cut.bot_add_count > 0 and cut.bot_in_one_layer:
        leaders.append((y_bot1, ox + bw - 35.0, f"{cut.bot_main_mark}", f"{cut.bot_main_count}Ø{cut.bot_main_diam} + {cut.bot_add_count}Ø{cut.bot_add_diam} ({cut.bot_add_mark})"))
    else:
        if cut.bot_add_count > 0:
            leaders.append((y_bot2, ox + bw - 35.0, cut.bot_add_mark, f"{cut.bot_add_count}Ø{cut.bot_add_diam}"))
        leaders.append((y_bot1, ox + bw - 35.0, cut.bot_main_mark, f"{cut.bot_main_count}Ø{cut.bot_main_diam}"))

    th_note = paper_h("rebar_note", sc)
    ys_resolved = resolve_vertical_label_collisions(
        [it[0] for it in leaders], text_height=th_note, min_gap_factor=2.6
    )
    x_tag = ox + bw + 170.0
    for (y_bar, x_bar, mk, txt), y_t in zip(leaders, ys_resolved):
        add_rebar_leader(msp, x_bar, y_bar, x_tag, y_t, mk, txt, float(sc))

    # Nhãn cốt đai nằm dưới mặt cắt
    add_text(
        msp,
        cut.stirrup_label,
        ox + bw * 0.5,
        oy - 235.0,
        height=th_note,
        layer="KC_TEXT",
    )
    add_text(
        msp,
        f"{cut.cut_name} ({cut.b_mm}x{cut.h_mm})",
        ox + bw * 0.5,
        oy - 355.0,
        height=paper_h("sub_note", sc) * 1.15,
        layer="KC_TEXT",
        bold=True,
    )
    add_text(
        msp,
        f"TL : 1/{sc}",
        ox + bw * 0.5,
        oy - 445.0,
        height=paper_h("rebar_note", sc) * 0.9,
        layer="KC_TEXT",
    )
    return ox + bw + 720.0, oy - 500.0


# ==============================================================================
# 2. VẼ MẶT CẮT DỌC 1 DÒNG DẦM (ĐẦY ĐỦ 3 VÙNG ĐAI, NÉT GÃY, LEADER CHỐNG ĐÈ)
# ==============================================================================
def _draw_beam_elevation_row_dxf(
    doc: Any,
    msp: Any,
    ox: float,
    oy: float,
    spec: BeamDetailingSpec,
    row: BeamRowSegment,
    scale: int = 25,
) -> Tuple[float, float]:
    """Vẽ 1 dòng mặt cắt dọc dầm (có thể là toàn tuyến hoặc 1 đoạn đã ngắt dòng bằng nét gãy)."""
    sc = int(scale)
    x_shift = ox - row.x_min_mm
    bh_max = float(spec.h_mm)
    y_top = oy + bh_max
    col_stub = 260.0

    # 1. Cột đỡ thuộc dòng hiện tại
    col_indices = sorted({i for s in row.span_indices for i in (s, s + 1)})
    for ci in col_indices:
        cx0 = x_shift + spec.col_x0_mm[ci]
        cx1 = x_shift + spec.col_x1_mm[ci]
        add_rect(msp, cx0, oy - col_stub, cx1, y_top + col_stub, layer="KC_NET_THAY")
        # Nét gãy ngang ở đầu trên/dưới cột
        insert_breakline(msp, 0.5 * (cx0 + cx1), y_top + col_stub, (cx1 - cx0) + 120.0, float(sc), rotation=90.0)
        insert_breakline(msp, 0.5 * (cx0 + cx1), oy - col_stub, (cx1 - cx0) + 120.0, float(sc), rotation=90.0)

    # 2. Thân dầm, cốt đai 3 vùng & Dim trên/dưới cho từng nhịp trong dòng
    top_dim_coords: List[float] = [x_shift + spec.col_x0_mm[col_indices[0]]]
    bot_dim_coords: List[float] = [x_shift + spec.col_x0_mm[col_indices[0]]]

    for s_idx in row.span_indices:
        sp = spec.spans[s_idx]
        sx0 = x_shift + sp.x_clear_start_mm
        sx1 = x_shift + sp.x_clear_end_mm
        yb = y_top - float(sp.h_mm)
        add_rect(msp, sx0, yb, sx1, y_top, layer="KC_NET_CAT")

        # Vẽ cốt đai thật theo đúng 3 vùng (50 | L_gối | L_nhịp | L_gối | 50)
        y_st0 = yb + 30.0
        y_st1 = y_top - 30.0
        z1_end = sx0 + sp.edge_gap_mm + sp.stirrup_sup_l_mm
        z2_end = sx1 - sp.edge_gap_mm - sp.stirrup_sup_r_mm

        xc = sx0 + sp.edge_gap_mm
        while xc <= z1_end + 1.0:
            msp.add_line((xc, y_st0), (xc, y_st1), dxfattribs={"layer": "KC_THEP_DAI"})
            xc += max(80.0, float(sp.s_sup_mm))
        xc = z1_end + max(100.0, float(sp.s_mid_mm))
        while xc < z2_end - 1.0:
            msp.add_line((xc, y_st0), (xc, y_st1), dxfattribs={"layer": "KC_THEP_DAI"})
            xc += max(100.0, float(sp.s_mid_mm))
        xc = z2_end
        while xc <= sx1 - sp.edge_gap_mm + 1.0:
            msp.add_line((xc, y_st0), (xc, y_st1), dxfattribs={"layer": "KC_THEP_DAI"})
            xc += max(80.0, float(sp.s_sup_mm))

        # Nhãn bước đai ngay dưới hàng Dim trên (chuẩn 1.pdf / 2.pdf)
        y_st_txt = y_top + 285.0
        th_d = paper_h("rebar_note", sc)
        add_text(msp, sp.stirrup_sup_label, 0.5 * (sx0 + sp.edge_gap_mm + z1_end), y_st_txt, height=th_d, layer="KC_TEXT")
        if sp.stirrup_mid_mm > 150.0:
            add_text(msp, sp.stirrup_mid_label, 0.5 * (z1_end + z2_end), y_st_txt, height=th_d, layer="KC_TEXT")
        add_text(msp, sp.stirrup_sup_label, 0.5 * (z2_end + sx1 - sp.edge_gap_mm), y_st_txt, height=th_d, layer="KC_TEXT")

        # Tọa độ chuỗi Dim trên: cột | 50 | L_gối | L_nhịp | L_gối | 50 | cột
        for val in (sx0, sx0 + sp.edge_gap_mm, z1_end, z2_end, sx1 - sp.edge_gap_mm, sx1, x_shift + spec.col_x1_mm[s_idx + 1]):
            if val > top_dim_coords[-1] + 1.0:
                top_dim_coords.append(val)

        # Tọa độ chuỗi Dim dưới: cột | đoạn cắt tăng cường nhịp | tăng cường nhịp | đoạn cắt | cột
        if sp.bot_add_len_mm > 100.0:
            b_pts = (
                sx0,
                sx0 + sp.bot_add_cut_l_mm,
                sx1 - sp.bot_add_cut_r_mm,
                sx1,
                x_shift + spec.col_x1_mm[s_idx + 1],
            )
        else:
            b_pts = (sx0, sx1, x_shift + spec.col_x1_mm[s_idx + 1])
        for val in b_pts:
            if val > bot_dim_coords[-1] + 1.0:
                bot_dim_coords.append(val)

    # 3. Vẽ các thanh thép dọc (clip gọn trong phạm vi [row.x_min_mm, row.x_max_mm])
    row_x0_w = x_shift + row.x_min_mm
    row_x1_w = x_shift + row.x_max_mm
    top_leaders: List[Tuple[float, float, str, str]] = []
    bot_leaders: List[Tuple[float, float, str, str]] = []

    for bar in spec.bars:
        bx0 = max(row.x_min_mm, bar.x_start_mm)
        bx1 = min(row.x_max_mm, bar.x_end_mm)
        if bx1 - bx0 < 25.0:
            continue
        gx0 = x_shift + bx0
        gx1 = x_shift + bx1
        y_b = (y_top - (38.0 if bar.layer_idx == 1 else 86.0)) if bar.is_top else (oy + (38.0 if bar.layer_idx == 1 else 86.0))

        pts: List[Tuple[float, float]] = []
        if bar.hook_left_mm > 0.0 and bar.x_start_mm >= row.x_min_mm - 1.0:
            dy_h = -bar.hook_left_mm if bar.is_top else bar.hook_left_mm
            pts.append((gx0, y_b + dy_h))
        pts.extend([(gx0, y_b), (gx1, y_b)])
        if bar.hook_right_mm > 0.0 and bar.x_end_mm <= row.x_max_mm + 1.0:
            dy_h = -bar.hook_right_mm if bar.is_top else bar.hook_right_mm
            pts.append((gx1, y_b + dy_h))

        msp.add_lwpolyline(pts, dxfattribs={"layer": "KC_THEP_CHU", "const_width": 12.0})

        # Gom danh sách leader cho từng thanh xuất hiện trên dòng này
        xm_bar = 0.5 * (gx0 + gx1)
        if bar.role == "top_main":
            xm_bar = x_shift + 0.5 * (spec.spans[row.span_indices[0]].x_clear_start_mm + spec.spans[row.span_indices[0]].x_clear_end_mm)
            top_leaders.append((xm_bar, y_b, bar.mark_no, bar.label))
        elif bar.role == "bot_main":
            xm_bar = x_shift + spec.spans[row.span_indices[0]].x_clear_start_mm + 0.22 * spec.spans[row.span_indices[0]].clear_span_mm
            bot_leaders.append((xm_bar, y_b, bar.mark_no, bar.label))
        elif bar.is_top:
            top_leaders.append((xm_bar, y_b, bar.mark_no, bar.label))
        else:
            bot_leaders.append((xm_bar, y_b, bar.mark_no, bar.label))

    # Gắn leader chống đè cho thép trên (kéo lên phía trên thân dầm) & thép dưới (kéo xuống dưới thân dầm)
    th_n = paper_h("rebar_note", sc)
    if top_leaders:
        top_ys = resolve_vertical_label_collisions(
            [y_top + 130.0 + (idx % 2) * 105.0 for idx in range(len(top_leaders))],
            text_height=th_n,
            min_gap_factor=2.6,
        )
        for (xb, yb_p, mk, txt), yt in zip(top_leaders, top_ys):
            add_rebar_leader(msp, xb, yb_p, xb + 95.0, yt, mk, txt, float(sc), anchor_style="tick45")

    if bot_leaders:
        bot_ys = resolve_vertical_label_collisions(
            [oy - 135.0 - (idx % 2) * 105.0 for idx in range(len(bot_leaders))],
            text_height=th_n,
            min_gap_factor=2.6,
        )
        for (xb, yb_p, mk, txt), yt in zip(bot_leaders, bot_ys):
            add_rebar_leader(msp, xb, yb_p, xb + 95.0, yt, mk, txt, float(sc), anchor_style="tick45")

    # 4. Ký hiệu vị trí mặt cắt ngang 1-1, 2-2... trên dòng dầm
    for cut in row.cut_sections:
        xc_w = x_shift + cut.x_cut_mm
        insert_section_cut_mark(msp, xc_w, y_top + 40.0, str(cut.cut_index), float(sc), rotation=0.0)
        insert_section_cut_mark(msp, xc_w, oy - 40.0, str(cut.cut_index), float(sc), rotation=180.0)

    # 5. Nét cắt gãy nếu dầm bị ngắt dòng
    if row.break_left:
        insert_breakline(msp, row_x0_w - 25.0, oy + bh_max * 0.5, bh_max + 2.0 * col_stub + 120.0, float(sc))
    if row.break_right:
        insert_breakline(msp, row_x1_w + 25.0, oy + bh_max * 0.5, bh_max + 2.0 * col_stub + 120.0, float(sc))

    # 6. Cao độ mặt dầm + Dim h_d đầu trái + 2 dải Dim trên/dưới + Dim tổng
    insert_elevation_mark(msp, row_x0_w - 60.0, y_top, f"+{spec.elevation_m:.3f}", float(sc))
    add_linear_dim(
        doc, msp, (row_x0_w, oy), (row_x0_w, y_top),
        base=(row_x0_w - 175.0, oy + bh_max * 0.5), scale=sc, angle=90.0,
    )
    add_dim_chain(doc, msp, top_dim_coords, ref_coord=y_top, dim_line_coord=y_top + 430.0, scale=sc, orientation="H")
    add_dim_chain(doc, msp, bot_dim_coords, ref_coord=oy, dim_line_coord=oy - 360.0, scale=sc, orientation="H")
    add_linear_dim(
        doc, msp, (row_x0_w, oy), (row_x1_w, oy),
        base=(0.5 * (row_x0_w + row_x1_w), oy - 540.0), scale=sc, angle=0.0,
    )

    # Tiêu đề mặt cắt dọc
    row_suffix = f" (ĐOẠN {row.row_index + 1})" if (row.break_left or row.break_right) else ""
    add_text(
        msp,
        f"{spec.title_label}{row_suffix}",
        0.5 * (row_x0_w + row_x1_w),
        oy - 720.0,
        height=paper_h("title", sc),
        layer="KC_TEXT",
        bold=True,
    )
    add_text(
        msp,
        f"TL : 1/{sc}",
        0.5 * (row_x0_w + row_x1_w),
        oy - 845.0,
        height=paper_h("rebar_note", sc),
        layer="KC_TEXT",
    )
    return row_x1_w, oy - 920.0


def draw_beam_detail_sheets(
    doc: Any,
    sheet_manager: A3SheetManager,
    info: ProjectInfo,
    results: ProjectResults,
    bbs_items: Optional[Sequence[Any]] = None,
    start_sheet_no: int = 10,
    max_sheets: int = 12,
) -> List[SheetSlot]:
    """Dựng các tờ A3 Chi tiết Dầm (TL 1/25, chuẩn 1.pdf & 2.pdf) có tự ngắt dòng dầm dài & cụm MC 1-1..n-n."""
    if not results.beam_results:
        return []

    raw_lines = group_beam_lines(info, results.beam_results)
    # Khử trùng lặp theo chữ ký (tầng điển hình có cùng beam_code & quy cách thép) để tránh xuất thừa chục tờ giống nhau
    unique_specs: List[BeamDetailingSpec] = []
    seen_sigs = set()
    for ln in raw_lines:
        spec = build_beam_detailing_spec(ln["spans"], info=info, bbs_items=bbs_items)
        sig = (
            spec.beam_code,
            spec.b_mm,
            spec.h_mm,
            round(spec.total_length_mm, -1),
            tuple((b.role, b.count, b.diam_mm) for b in spec.bars),
        )
        if sig in seen_sigs:
            continue
        seen_sigs.add(sig)
        unique_specs.append(spec)

    if not unique_specs:
        return []

    msp = doc.modelspace()
    scale = 25
    slots: List[SheetSlot] = []
    sh_no = int(start_sheet_no)

    # Phân nhóm: dầm ngắn 1 dòng có thể xếp 2 dầm/tờ (chuẩn 1.pdf: DN1 + DN2); dầm dài ngắt dòng vẽ riêng tờ (chuẩn 2.pdf: DD1)
    short_specs: List[BeamDetailingSpec] = []
    long_specs: List[BeamDetailingSpec] = []
    for sp in unique_specs:
        rows = split_beam_spec_into_rows(sp, max_row_length_mm=8400.0)
        if len(rows) == 1 and sp.total_length_mm <= 5600.0 and len(sp.cut_sections) <= 3:
            short_specs.append(sp)
        else:
            long_specs.append(sp)

    # 1. Xuất các dầm ngắn (2 dầm/tờ giống 1.pdf: mặt cắt dọc bên trái, MC 1-1..3-3 bên phải)
    for i in range(0, len(short_specs), 2):
        if len(slots) >= max_sheets:
            break
        pair = short_specs[i : i + 2]
        codes_lbl = ", ".join(s.beam_code for s in pair)
        slot = sheet_manager.allocate_sheet(
            sheet_code=f"KC-{sh_no:02d}",
            sheet_title=f"CHI TIẾT DẦM {codes_lbl}",
            scale=scale,
        )
        sh_no += 1
        slots.append(slot)

        for idx_p, sp in enumerate(pair):
            row0 = split_beam_spec_into_rows(sp, max_row_length_mm=8400.0)[0]
            y_band_top = slot.draw_y1 - 650.0 - idx_p * (slot.draw_h * 0.49)
            oy_beam = y_band_top - float(sp.h_mm) - 520.0
            ox_beam = slot.draw_x0 + 380.0
            rx_elev, _ = _draw_beam_elevation_row_dxf(doc, msp, ox_beam, oy_beam, sp, row0, scale=scale)

            # Xếp 3 mặt cắt ngang MC 1-1, MC 2-2, MC 3-3 ngay bên phải mặt cắt dọc (giống 1.pdf)
            sec_x = max(rx_elev + 420.0, slot.draw_x0 + 5400.0)
            sec_step = max(1150.0, (slot.draw_x1 - sec_x) / max(1, len(row0.cut_sections)))
            for j, cut in enumerate(row0.cut_sections):
                draw_beam_cross_section_dxf(doc, msp, sec_x + j * sec_step, oy_beam, cut, scale=scale)

    # 2. Xuất các dầm dọc liên tục / dầm dài (tự ngắt dòng, mỗi dòng kèm cụm MC bên dưới giống 2.pdf)
    for sp in long_specs:
        if len(slots) >= max_sheets:
            break
        rows = split_beam_spec_into_rows(sp, max_row_length_mm=8400.0)
        for r_chunk_start in range(0, len(rows), 2):
            if len(slots) >= max_sheets:
                break
            chunk = rows[r_chunk_start : r_chunk_start + 2]
            slot = sheet_manager.allocate_sheet(
                sheet_code=f"KC-{sh_no:02d}",
                sheet_title=f"CHI TIẾT DẦM LIÊN TỤC {sp.beam_code}",
                scale=scale,
            )
            sh_no += 1
            slots.append(slot)

            band_h = slot.draw_h / max(1, len(chunk))
            for idx_c, row in enumerate(chunk):
                y_band_top = slot.draw_y1 - 500.0 - idx_c * band_h
                oy_beam = y_band_top - float(sp.h_mm) - 460.0
                ox_beam = slot.draw_x0 + 420.0
                _, bot_y = _draw_beam_elevation_row_dxf(doc, msp, ox_beam, oy_beam, sp, row, scale=scale)

                # Xếp hàng ngang các Mặt cắt ngang MC k-k ngay bên dưới dòng dầm (giống 2.pdf)
                cuts = row.cut_sections[:6]
                if cuts:
                    sec_y = max(slot.draw_y0 + 560.0, bot_y - float(sp.h_mm) - 240.0)
                    sec_step = min(1550.0, (slot.draw_w - 600.0) / max(1, len(cuts)))
                    for j, cut in enumerate(cuts):
                        draw_beam_cross_section_dxf(
                            doc, msp, slot.draw_x0 + 360.0 + j * sec_step, sec_y, cut, scale=scale
                        )

    return slots


# ==============================================================================
# 3. VẼ MẶT BẰNG & MẶT CẮT CỘT CHUẨN c.pdf (MB TL 1/50 + MC TL 1/25)
# ==============================================================================
def _draw_column_section_scaled_dxf(
    doc: Any,
    msp: Any,
    ox: float,
    oy: float,
    col_spec: ColumnSectionSpec,
    sheet_scale: int,
    section_scale: int = 25,
) -> float:
    """Vẽ 1 Mặt cắt ngang Cột TL 1/25 trên tờ A3 tỷ lệ sheet_scale (phóng f = sheet_scale/25, Dim giá trị thật)."""
    f = float(sheet_scale) / float(section_scale)
    bw = float(col_spec.b_mm) * f
    bh = float(col_spec.h_mm) * f
    cov_s = (25.0 + float(col_spec.stirrup_diam_mm) * 0.5) * f

    # 1. Bao bê tông + Đai bao ngoài + móc 135° + Đai C (khi >= 6 thanh)
    add_rect(msp, ox, oy, ox + bw, oy + bh, layer="KC_NET_CAT")
    add_rect(msp, ox + cov_s, oy + cov_s, ox + bw - cov_s, oy + bh - cov_s, layer="KC_THEP_DAI")
    msp.add_line(
        (ox + bw - cov_s, oy + bh - cov_s),
        (ox + bw - cov_s - 34.0 * f, oy + bh - cov_s - 34.0 * f),
        dxfattribs={"layer": "KC_THEP_DAI"},
    )
    for (p1, p2) in col_spec.c_ties_segments_mm:
        msp.add_line(
            (ox + p1[0] * f, oy + p1[1] * f),
            (ox + p2[0] * f, oy + p2[1] * f),
            dxfattribs={"layer": "KC_THEP_DAI"},
        )

    # 2. Chấm tròn đặc các thanh thép dọc
    r_dot = max(7.0, float(col_spec.rebar_diam_mm) * 0.55) * f
    for (bx, by) in col_spec.bar_coords_mm:
        add_filled_dot(msp, ox + bx * f, oy + by * f, radius=r_dot, layer="KC_THEP_CHU", color=1)

    # 3. Dim b & h hiển thị đúng kích thước thật (mm) bằng text_override
    add_linear_dim(
        doc, msp, (ox, oy), (ox + bw, oy),
        base=(ox + bw * 0.5, oy - 3.6 * sheet_scale),
        scale=sheet_scale, angle=0.0, text_override=str(col_spec.b_mm),
    )
    add_linear_dim(
        doc, msp, (ox, oy), (ox, oy + bh),
        base=(ox - 3.6 * sheet_scale, oy + bh * 0.5),
        scale=sheet_scale, angle=90.0, text_override=str(col_spec.h_mm),
    )

    # 4. Nhãn thép hàng trên / đai / hàng dưới (trình bày gọn ngay trên & dưới mặt cắt chuẩn c.pdf)
    th_n = paper_h("rebar_note", sheet_scale)
    add_text(
        msp,
        f"{col_spec.top_row_count}Ø{col_spec.rebar_diam_mm}",
        ox + bw * 0.5,
        oy + bh + 3.2 * sheet_scale,
        height=th_n,
        layer="KC_TEXT",
        bold=True,
    )
    add_text(
        msp,
        col_spec.stirrup_label,
        ox + bw + 2.2 * sheet_scale,
        oy + bh * 0.5,
        height=th_n,
        layer="KC_TEXT",
        align=TextEntityAlignment.MIDDLE_LEFT,
    )
    bot_txt = f"{col_spec.bot_row_count}Ø{col_spec.rebar_diam_mm}"
    if col_spec.mid_side_count > 0:
        bot_txt += f" (+{col_spec.mid_side_count}Ø{col_spec.rebar_diam_mm} giữa)"
    add_text(
        msp,
        bot_txt,
        ox + bw * 0.5,
        oy - 7.0 * sheet_scale,
        height=th_n,
        layer="KC_TEXT",
        bold=True,
    )

    # Tiêu đề mặt cắt cột
    add_text(
        msp,
        f"MẶT CẮT CỘT {col_spec.type_code} ({col_spec.b_mm}x{col_spec.h_mm})",
        ox + bw * 0.5,
        oy - 11.2 * sheet_scale,
        height=paper_h("sub_note", sheet_scale) * 1.1,
        layer="KC_TEXT",
        bold=True,
    )
    add_text(
        msp,
        f"TL : 1/{section_scale}",
        ox + bw * 0.5,
        oy - 14.2 * sheet_scale,
        height=th_n * 0.9,
        layer="KC_TEXT",
    )
    return ox + bw + 14.0 * sheet_scale


def draw_column_sheets(
    doc: Any,
    sheet_manager: A3SheetManager,
    info: ProjectInfo,
    results: ProjectResults,
    bbs_items: Optional[Sequence[Any]] = None,
    start_sheet_no: int = 4,
    max_sheets: int = 6,
) -> List[SheetSlot]:
    """Dựng các tờ A3 Mặt bằng & Mặt cắt Cột (chuẩn c.pdf: MB TL 1/50 + hàng ngang MC C1, C2... TL 1/25)."""
    info.ensure_story_layouts()
    if not info.stories:
        return []

    msp = doc.modelspace()
    slots: List[SheetSlot] = []
    sh_no = int(start_sheet_no)

    # Gom các tầng có bố trí & tiết diện/thép cột giống hệt nhau để gộp thành 1 tờ (VD: Tầng 2–3)
    grouped: List[Tuple[List[str], ColumnStorySheetSpec]] = []
    sig_index: Dict[Any, int] = {}
    for s_idx in range(len(info.stories)):
        spec = build_column_story_sheet_spec(info, results.column_results, story_index=s_idx, bbs_items=bbs_items)
        sig = (
            tuple((p.axis_id, p.type_code, p.b_mm, p.h_mm) for p in spec.plan_items),
            tuple((t.type_code, t.rebar_count, t.rebar_diam_mm, t.stirrup_label) for t in spec.section_types),
        )
        if sig in sig_index:
            grouped[sig_index[sig]][0].append(spec.story_name)
        else:
            sig_index[sig] = len(grouped)
            grouped.append(([spec.story_name], spec))

    for st_names, spec in grouped[:max_sheets]:
        plan_w = spec.x_coords_mm[-1] if spec.x_coords_mm else 4000.0
        plan_l = spec.y_coords_mm[-1] if spec.y_coords_mm else 12000.0
        # Tự xoay ngang nhà (trục dài Y nằm ngang theo chiều rộng A3 420mm, chuẩn c.pdf!)
        rotate_plan = plan_l > plan_w * 1.15
        disp_w = plan_l if rotate_plan else plan_w
        disp_h = plan_w if rotate_plan else plan_l

        sc = recommend_plan_scale(disp_w, disp_h * 2.15, margin_mm=3800.0)
        st_lbl = st_names[0] if len(st_names) == 1 else f"{st_names[0]} – {st_names[-1]}"
        slot = sheet_manager.allocate_sheet(
            sheet_code=f"KC-{sh_no:02d}",
            sheet_title=f"MẶT BẰNG & MẶT CẮT CỘT {st_lbl.upper()}",
            scale=sc,
            scale_text=f"1/{sc} - 1/25",
        )
        sh_no += 1
        slots.append(slot)

        # Định tâm Mặt bằng Cột ở nửa trên tờ A3 (giống c.pdf)
        ox = slot.draw_x0 + 0.5 * (slot.draw_w - disp_w)
        oy = slot.draw_y1 - disp_h - 32.0 * sc

        def _tx(x_mm: float, y_mm: float) -> Tuple[float, float]:
            if rotate_plan:
                return ox + y_mm, oy + (plan_w - x_mm)
            return ox + x_mm, oy + y_mm

        # 1. Lưới trục & vòng tròn trục 2 đầu (BLK_TRUC)
        ext = 20.0 * sc
        h_coords = spec.y_coords_mm if rotate_plan else spec.x_coords_mm
        h_labels = spec.y_labels if rotate_plan else spec.x_labels
        v_coords = [plan_w - v for v in spec.x_coords_mm] if rotate_plan else spec.y_coords_mm
        v_labels = spec.x_labels if rotate_plan else spec.y_labels

        for hc, hl in zip(h_coords, h_labels):
            gx = ox + hc
            msp.add_line((gx, oy - ext), (gx, oy + disp_h + ext), dxfattribs={"layer": "KC_TRUC"})
            insert_axis_bubble(msp, gx, oy + disp_h + ext + 5.0 * sc, hl, float(sc))
            insert_axis_bubble(msp, gx, oy - ext - 5.0 * sc, hl, float(sc))
        for vc, vl in zip(v_coords, v_labels):
            gy = oy + vc
            msp.add_line((ox - ext, gy), (ox + disp_w + ext, gy), dxfattribs={"layer": "KC_TRUC"})
            insert_axis_bubble(msp, ox - ext - 5.0 * sc, gy, vl, float(sc))
            insert_axis_bubble(msp, ox + disp_w + ext + 5.0 * sc, gy, vl, float(sc))

        # 2. Khung bao sơ đồ tầng & Cột tô đặc SOLID + nhãn C1(200x200)
        add_rect(msp, ox, oy, ox + disp_w, oy + disp_h, layer="KC_NET_THAY")
        edge_h_pts = sorted({0.0, disp_w})
        edge_v_pts = sorted({0.0, disp_h})
        for it in spec.plan_items:
            p0 = _tx(it.x0_mm, it.y0_mm)
            p1 = _tx(it.x1_mm, it.y1_mm)
            rx0, rx1 = min(p0[0], p1[0]), max(p0[0], p1[0])
            ry0, ry1 = min(p0[1], p1[1]), max(p0[1], p1[1])
            add_solid_rect(msp, rx0, ry0, rx1, ry1, layer="KC_COT_SOLID", color=7)
            add_rect(msp, rx0, ry0, rx1, ry1, layer="KC_NET_CAT")
            edge_h_pts.extend([rx0 - ox, rx1 - ox])
            edge_v_pts.extend([ry0 - oy, ry1 - oy])

            # Nhãn tên + tiết diện đặt gọn cạnh cột
            lbl_c = f"{it.type_code}({it.b_mm}x{it.h_mm})"
            add_text(
                msp,
                lbl_c,
                rx1 + 1.5 * sc,
                ry1 + 2.2 * sc,
                height=paper_h("rebar_note", sc) * 0.9,
                layer="KC_TEXT",
                align=TextEntityAlignment.MIDDLE_LEFT,
            )

        # 3. Chuỗi 3 hàng Dim chuẩn c.pdf (hàng 1: thông thủy mép cột, hàng 2: tim trục, hàng 3: tổng)
        clean_h_edges = sorted({round(v, 0) for v in edge_h_pts if -1.0 <= v <= disp_w + 1.0})
        add_dim_chain(doc, msp, [ox + v for v in clean_h_edges], ref_coord=oy + disp_h, dim_line_coord=oy + disp_h + 6.0 * sc, scale=sc, orientation="H")
        add_dim_chain(doc, msp, [ox + v for v in h_coords], ref_coord=oy + disp_h, dim_line_coord=oy + disp_h + 12.0 * sc, scale=sc, orientation="H")
        add_linear_dim(doc, msp, (ox, oy + disp_h), (ox + disp_w, oy + disp_h), base=(ox + disp_w * 0.5, oy + disp_h + 17.5 * sc), scale=sc, angle=0.0)

        clean_v_edges = sorted({round(v, 0) for v in edge_v_pts if -1.0 <= v <= disp_h + 1.0})
        add_dim_chain(doc, msp, [oy + v for v in clean_v_edges], ref_coord=ox + disp_w, dim_line_coord=ox + disp_w + 6.5 * sc, scale=sc, orientation="V")
        add_linear_dim(doc, msp, (ox + disp_w, oy), (ox + disp_w, oy + disp_h), base=(ox + disp_w + 12.5 * sc, oy + disp_h * 0.5), scale=sc, angle=90.0)

        # Tiêu đề Mặt bằng Cột
        add_text(
            msp,
            f"MẶT BẰNG BỐ TRÍ CỘT {st_lbl.upper()}",
            ox + disp_w * 0.5,
            oy - 31.0 * sc,
            height=paper_h("title", sc),
            layer="KC_TEXT",
            bold=True,
        )
        add_text(
            msp,
            f"TL : 1/{sc}",
            ox + disp_w * 0.5,
            oy - 36.0 * sc,
            height=paper_h("rebar_note", sc),
            layer="KC_TEXT",
        )

        # 4. Nửa dưới tờ A3: Ghi chú bê tông cột + Hàng ngang Mặt cắt Cột TL 1/25 (C1, C2, C3...)
        add_text(
            msp,
            f"GHI CHÚ: CỘT BTCT {spec.concrete_grade} — THÉP CHỦ {info.materials.main_rebar_grade} — ĐAI {info.materials.stirrup_rebar_grade} (THEO TCVN 5574:2018)",
            slot.draw_x0 + 4.0 * sc,
            slot.draw_y0 + 56.0 * sc,
            height=paper_h("rebar_note", sc),
            layer="KC_TEXT",
            bold=True,
            align=TextEntityAlignment.MIDDLE_LEFT,
        )

        sec_types = spec.section_types[:8]
        if sec_types:
            sec_y = slot.draw_y0 + 22.0 * sc
            step_x = min(68.0 * sc, (slot.draw_w - 22.0 * sc) / max(1, len(sec_types)))
            cur_sx = slot.draw_x0 + 14.0 * sc
            for c_spec in sec_types:
                _draw_column_section_scaled_dxf(doc, msp, cur_sx, sec_y, c_spec, sheet_scale=sc, section_scale=25)
                cur_sx += step_x

    return slots


def export_beams_dxf_bytes(
    info: ProjectInfo,
    results: ProjectResults,
    bbs_items: Optional[Sequence[Any]] = None,
) -> bytes:
    """Xuất riêng bộ tờ bản vẽ Chi tiết Dầm (TL 1/25, có Paper Space Layouts A3) dưới dạng bytes .dxf."""
    doc = create_standard_dxf_doc()
    mgr = A3SheetManager(doc, info=info)
    draw_beam_detail_sheets(doc, mgr, info, results, bbs_items=bbs_items, start_sheet_no=10)
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue().encode("utf-8")


def export_columns_dxf_bytes(
    info: ProjectInfo,
    results: ProjectResults,
    bbs_items: Optional[Sequence[Any]] = None,
) -> bytes:
    """Xuất riêng bộ tờ bản vẽ Mặt bằng & Mặt cắt Cột (TL 1/50 & 1/25, có Paper Space Layouts A3) dưới dạng bytes .dxf."""
    doc = create_standard_dxf_doc()
    mgr = A3SheetManager(doc, info=info)
    draw_column_sheets(doc, mgr, info, results, bbs_items=bbs_items, start_sheet_no=4)
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue().encode("utf-8")
