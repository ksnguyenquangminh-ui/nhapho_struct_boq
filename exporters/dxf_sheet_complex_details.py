"""Tờ bản vẽ AutoCAD (.dxf) A3 Chi tiết Cấu tạo Phức tạp chuẩn TCVN 5574:2018 & TCVN 6084:2012.

Gồm 4 chi tiết kỹ thuật chuyên sâu đặt gọn trong 1 tờ A3 tỷ lệ 1/25:
1. Móng biên lệch tâm & Dầm giằng cân bằng (Strap Beam) chịu mô-men âm căng thớ trên.
2. Mối nối thép cột (so le <= 50%), bẻ cổ chai 1:6 & vùng dồn đai nút khung.
3. Chi tiết gia cường lỗ mở sàn (2Ø12 song song 4 mép + 2Ø12 xiên 45° tại 4 góc).
4. Chi tiết phóng đại Góc Vách Hầm – Bản đáy – PVC Waterstop (+300 mm) hoặc Nút khung Dầm–Cột biên.
"""

from __future__ import annotations

import io
from typing import Any

from ezdxf.enums import TextEntityAlignment

from core.cad.complex_detailing_specs import (
    BasementCornerOrJointSpec,
    ColumnSpliceDetailSpec,
    ComplexDetailingBundle,
    OpeningReinforcementItem,
    StrapBeamDetailSpec,
    build_complex_detailing_specs,
)
from exporters.cad_standards import (
    A3SheetManager,
    SheetSlot,
    add_filled_dot,
    add_linear_dim,
    add_pattern_rect,
    add_rebar_leader,
    add_rect,
    add_text,
    create_standard_dxf_doc,
    insert_breakline,
    insert_elevation_mark,
    paper_h,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


def _draw_strap_beam_detail(
    doc: Any,
    msp: Any,
    ox: float,
    oy: float,
    sp: StrapBeamDetailSpec,
    sc: int = 25,
) -> None:
    """Ô 1 (Trên trái): Mặt cắt dọc + Mặt cắt ngang Móng biên lệch tâm & Đà kiềng gánh lệch tâm (Strap Beam)."""
    # Tỷ lệ hình chiếu dọc thu gọn 1/50 (f = 0.5 trên tờ 1/25) để nằm gọn ô trên trái, Dim giữ số thật
    f = 0.5
    L_f = min(2200.0, max(1200.0, float(sp.L_mm))) * f
    H_f = min(750.0, max(450.0, float(sp.H_mm))) * f
    L_sp = min(4600.0, max(2600.0, float(sp.strap_span_m) * 1000.0)) * f
    sb_h = float(sp.strap_h_mm) * f
    sb_b = float(sp.strap_b_mm) * f
    col_w = 250.0 * f
    lt = 100.0 * f

    # 1. Đường ranh đất bên trái (nét tâm dài KC_TRUC)
    msp.add_line((ox, oy - 220.0), (ox, oy + H_f + sb_h + 420.0), dxfattribs={"layer": "KC_TRUC"})
    add_text(msp, "RANH ĐẤT", ox - 60.0, oy + H_f + sb_h + 260.0, height=paper_h("rebar_note", sc) * 0.9, layer="KC_TEXT", rotation=90.0, bold=True)

    # 2. BT lót & Đài móng biên lệch tâm (sát ranh đất bên trái)
    add_rect(msp, ox, oy - lt, ox + L_f + 50.0, oy, layer="KC_NET_THAY")
    add_pattern_rect(msp, ox, oy - lt, ox + L_f + 50.0, oy, pattern_name="AR-CONC", pattern_scale=sc * 0.3, layer="KC_HATCH")
    add_rect(msp, ox, oy, ox + L_f, oy + H_f, layer="KC_NET_CAT")

    # Cột biên sát ranh & Cột trong cách L_strap
    x_col_edge = ox + col_w * 0.5
    x_col_in = ox + L_sp
    y_sb_bot = oy + H_f - sb_h * 0.35
    y_sb_top = y_sb_bot + sb_h

    # Cổ cột biên (sát mép trái móng)
    add_rect(msp, ox, oy + H_f, ox + col_w, y_sb_top + 360.0, layer="KC_NET_CAT")
    insert_breakline(msp, x_col_edge, y_sb_top + 360.0, col_w + 110.0, float(sc), rotation=90.0)

    # Đài móng cột trong (minh họa gọn) + Cổ cột trong
    w_in_f = 900.0 * f
    add_rect(msp, x_col_in - w_in_f * 0.5, oy, x_col_in + w_in_f * 0.5, oy + H_f, layer="KC_NET_CAT")
    add_rect(msp, x_col_in - col_w * 0.5, oy + H_f, x_col_in + col_w * 0.5, y_sb_top + 360.0, layer="KC_NET_CAT")
    insert_breakline(msp, x_col_in, y_sb_top + 360.0, col_w + 110.0, float(sc), rotation=90.0)

    # 3. Thân Dầm giằng cân bằng (Strap Beam) nối cột biên -> cột trong
    add_rect(msp, ox + col_w, y_sb_bot, x_col_in - col_w * 0.5, y_sb_top, layer="KC_NET_CAT")

    # Thép chủ lớp TRÊN căng kéo chính (bẻ móc xuống sâu vào móng biên & cột trong)
    y_tbar = y_sb_top - 26.0
    y_bbar = y_sb_bot + 26.0
    msp.add_lwpolyline(
        [(ox + 22.0, oy + 55.0), (ox + 22.0, y_tbar), (x_col_in + col_w * 0.5 - 22.0, y_tbar), (x_col_in + col_w * 0.5 - 22.0, oy + 90.0)],
        dxfattribs={"layer": "KC_THEP_CHU", "const_width": 12.0},
    )
    # Thép chủ lớp DƯỚI cấu tạo
    msp.add_lwpolyline(
        [(ox + 34.0, y_bbar + 90.0), (ox + 34.0, y_bbar), (x_col_in + col_w * 0.5 - 34.0, y_bbar)],
        dxfattribs={"layer": "KC_THEP_CHU", "const_width": 9.0},
    )
    # Cốt đai dầm giằng (dày 2 đầu, thưa giữa)
    xs = ox + col_w + 45.0
    while xs < x_col_in - col_w * 0.5 - 35.0:
        msp.add_line((xs, y_bbar), (xs, y_tbar), dxfattribs={"layer": "KC_THEP_DAI"})
        near_end = (xs - (ox + col_w) < 420.0) or ((x_col_in - col_w * 0.5) - xs < 420.0)
        xs += 65.0 if near_end else 105.0

    # Dim độ lệch tâm e & nhịp nối L_strap (giá trị thật mm)
    e_draw = max(140.0, L_f * 0.5 - col_w * 0.5)
    add_linear_dim(
        doc, msp, (x_col_edge, oy), (x_col_edge + e_draw, oy),
        base=(x_col_edge + e_draw * 0.5, oy - 190.0), scale=sc, angle=0.0,
        text_override=f"e={int(round(sp.eccentricity_m * 1000))}",
    )
    add_linear_dim(
        doc, msp, (x_col_edge, oy), (x_col_in, oy),
        base=(0.5 * (x_col_edge + x_col_in), oy - 330.0), scale=sc, angle=0.0,
        text_override=f"L={int(round(sp.strap_span_m * 1000))}",
    )

    # Leader chuẩn TCVN 6084:2012 (tick45 trên khai triển dọc)
    xm_sb = 0.5 * (ox + col_w + x_col_in - col_w * 0.5)
    add_rebar_leader(msp, xm_sb - 180.0, y_tbar, xm_sb - 60.0, y_sb_top + 250.0, "S1", f"THÉP TRÊN (CHỊU M⁻={sp.M_strap_top_kNm:.1f} kNm): {sp.top_rebar_label}", float(sc), anchor_style="tick45")
    add_rebar_leader(msp, xm_sb + 90.0, y_bbar, xm_sb + 260.0, y_sb_bot - 140.0, "S2", f"THÉP DƯỚI: {sp.bot_rebar_label} | ĐAI {sp.stirrup_label}", float(sc), anchor_style="tick45")

    # 4. Mặt cắt ngang Dầm giằng cân bằng bên phải (tỷ lệ thật 1/25)
    sx0 = x_col_in + w_in_f * 0.5 + 360.0
    sy0 = oy + 140.0
    bw_r, bh_r = float(sp.strap_b_mm), float(sp.strap_h_mm)
    add_rect(msp, sx0, sy0, sx0 + bw_r, sy0 + bh_r, layer="KC_NET_CAT")
    add_rect(msp, sx0 + 35.0, sy0 + 35.0, sx0 + bw_r - 35.0, sy0 + bh_r - 35.0, layer="KC_THEP_DAI")
    for xb in (sx0 + 48.0, sx0 + bw_r * 0.5, sx0 + bw_r - 48.0):
        add_filled_dot(msp, xb, sy0 + bh_r - 48.0, radius=10.0, layer="KC_THEP_CHU", color=1)
    for xb in (sx0 + 48.0, sx0 + bw_r - 48.0):
        add_filled_dot(msp, xb, sy0 + 48.0, radius=8.5, layer="KC_THEP_CHU", color=1)
    add_linear_dim(doc, msp, (sx0, sy0), (sx0 + bw_r, sy0), base=(sx0 + bw_r * 0.5, sy0 - 125.0), scale=sc, angle=0.0)
    add_linear_dim(doc, msp, (sx0, sy0), (sx0, sy0 + bh_r), base=(sx0 - 125.0, sy0 + bh_r * 0.5), scale=sc, angle=90.0)
    add_rebar_leader(msp, sx0 + bw_r - 48.0, sy0 + bh_r - 48.0, sx0 + bw_r + 170.0, sy0 + bh_r - 10.0, "S1", sp.top_rebar_label, float(sc), anchor_style="dot")
    add_rebar_leader(msp, sx0 + bw_r - 48.0, sy0 + 48.0, sx0 + bw_r + 170.0, sy0 + 55.0, "S2", f"{sp.bot_rebar_label} | {sp.stirrup_label}", float(sc), anchor_style="dot")

    add_text(
        msp,
        f"1. MÓNG BIÊN LỆCH TÂM {sp.foundation_id} ({sp.axis_id}) & DẦM GIẰNG CÂN BẰNG {sp.strap_b_mm}x{sp.strap_h_mm} ({sp.status_label})",
        ox + 1500.0,
        oy - 520.0,
        height=paper_h("sub_note", sc) * 1.1,
        layer="KC_TEXT",
        bold=True,
    )


def _draw_column_splice_detail(
    doc: Any,
    msp: Any,
    ox: float,
    oy: float,
    cs: ColumnSpliceDetailSpec,
    sc: int = 25,
) -> None:
    """Ô 2 (Trên phải): Mối nối thép cột so le <= 50%, bẻ cổ chai 1:6 & vùng dồn đai chân/đầu cột."""
    cw = max(250.0, float(cs.h_mm))
    ch_draw = 1850.0  # Chiều cao biểu diễn có nét ngắt giữa thân cột
    slab_h = 120.0
    beam_h = 380.0
    y_bot_slab = oy
    y_top_beam_bot = oy + ch_draw - beam_h
    y_top_slab = oy + ch_draw

    # Sàn dưới & Dầm-Sàn trên
    add_rect(msp, ox - 320.0, y_bot_slab - slab_h, ox + cw + 320.0, y_bot_slab, layer="KC_NET_THAY")
    add_rect(msp, ox - 320.0, y_top_beam_bot, ox + cw + 320.0, y_top_slab, layer="KC_NET_THAY")
    # Thân cột (thu nhẹ 25mm phía trên minh họa bẻ cổ chai 1:6)
    add_rect(msp, ox, y_bot_slab, ox + cw, y_top_slab + 360.0, layer="KC_NET_CAT")
    insert_breakline(msp, ox + cw * 0.5, y_top_slab + 360.0, cw + 140.0, float(sc), rotation=90.0)
    insert_breakline(msp, ox + cw * 0.5, y_bot_slab - slab_h - 140.0, cw + 140.0, float(sc), rotation=90.0)

    # Thép dọc cột: 2 thanh chính trái/phải + nối chồng so le 2 mức <= 50% (l_lap)
    xl, xr = ox + 35.0, ox + cw - 35.0
    y_lap1_a = y_bot_slab + 360.0
    y_lap1_b = y_lap1_a + 420.0
    y_lap2_a = y_bot_slab + 620.0
    y_lap2_b = y_lap2_a + 420.0

    # Thanh trái nối mức 1 + bẻ cổ chai 1:6 ở nút dầm trên
    msp.add_lwpolyline([(xl, y_bot_slab - slab_h - 100.0), (xl, y_lap1_b)], dxfattribs={"layer": "KC_THEP_CHU", "const_width": 11.0})
    msp.add_lwpolyline([(xl + 16.0, y_lap1_a), (xl + 16.0, y_top_beam_bot), (xl + 38.0, y_top_slab), (xl + 38.0, y_top_slab + 320.0)], dxfattribs={"layer": "KC_THEP_CHU", "const_width": 11.0})
    # Thanh phải nối mức 2 (so le >= 1.3*l_lap)
    msp.add_lwpolyline([(xr, y_bot_slab - slab_h - 100.0), (xr, y_lap2_b)], dxfattribs={"layer": "KC_THEP_CHU", "const_width": 11.0})
    msp.add_lwpolyline([(xr - 16.0, y_lap2_a), (xr - 16.0, y_top_beam_bot), (xr - 38.0, y_top_slab), (xr - 38.0, y_top_slab + 320.0)], dxfattribs={"layer": "KC_THEP_CHU", "const_width": 11.0})

    # Cốt đai: dồn dày ở vùng chân cột (lc), vùng đầu cột (lc) và trong lõi nút khung
    y_st = y_bot_slab + 45.0
    while y_st < y_top_slab + 280.0:
        in_confine = (
            (y_st <= y_bot_slab + 460.0)
            or (y_st >= y_top_beam_bot - 420.0)
        )
        msp.add_line((xl, y_st), (xr, y_st), dxfattribs={"layer": "KC_THEP_DAI"})
        y_st += 65.0 if in_confine else 140.0

    # Dim vùng dồn đai lc & chiều dài nối l_lap
    add_linear_dim(
        doc, msp, (ox, y_bot_slab), (ox, y_bot_slab + 460.0),
        base=(ox - 190.0, y_bot_slab + 230.0), scale=sc, angle=90.0,
        text_override=f"lc={cs.confine_zone_mm}",
    )
    add_linear_dim(
        doc, msp, (ox, y_lap1_a), (ox, y_lap1_b),
        base=(ox - 340.0, 0.5 * (y_lap1_a + y_lap1_b)), scale=sc, angle=90.0,
        text_override=f"Llap={cs.lap_length_mm}",
    )

    add_rebar_leader(msp, xr - 16.0, 0.5 * (y_lap2_a + y_lap2_b), ox + cw + 340.0, 0.5 * (y_lap2_a + y_lap2_b) + 120.0, "C1", f"THÉP DỌC {cs.rebar_label} ({cs.rebar_grade}) | NỐI SO LE ≤ 50%", float(sc), anchor_style="tick45")
    add_rebar_leader(msp, xr, y_top_beam_bot + 160.0, ox + cw + 340.0, y_top_slab + 60.0, "C2", f"BẺ CỔ CHAI {cs.bottleneck_slope} | ĐAI LÕI NÚT Ø{cs.stirrup_diam_mm}a{cs.stirrup_confine_spacing_mm}", float(sc), anchor_style="tick45")
    add_rebar_leader(msp, xr, y_bot_slab + 220.0, ox + cw + 340.0, y_bot_slab + 240.0, "C3", f"VÙNG DỒN ĐAI lc={cs.confine_zone_mm}: {cs.stirrup_label}", float(sc), anchor_style="tick45")

    add_text(
        msp,
        f"2. CHI TIẾT MỐI NỐI CỘT {cs.col_id} ({cs.b_mm}x{cs.h_mm}) & DỒN ĐAI NÚT KHUNG",
        ox + cw * 0.5 + 340.0,
        oy - 440.0,
        height=paper_h("sub_note", sc) * 1.1,
        layer="KC_TEXT",
        bold=True,
    )


def _draw_slab_opening_detail(
    doc: Any,
    msp: Any,
    ox: float,
    oy: float,
    op: OpeningReinforcementItem,
    sc: int = 25,
) -> None:
    """Ô 3 (Dưới trái): Chi tiết gia cường lỗ mở sàn (2Ø12 song song 4 mép + 2Ø12 xiên 45° tại 4 góc)."""
    ow = min(1300.0, max(650.0, float(op.width_mm)))
    ol = min(1300.0, max(650.0, float(op.length_mm)))
    anc = 420.0

    # Viền sàn xung quanh + Lỗ mở gạch chéo nét đứt
    add_rect(msp, ox - anc - 120.0, oy - anc - 120.0, ox + ow + anc + 120.0, oy + ol + anc + 120.0, layer="KC_NET_THAY")
    add_rect(msp, ox, oy, ox + ow, oy + ol, layer="KC_NET_CAT")
    msp.add_line((ox, oy), (ox + ow, oy + ol), dxfattribs={"layer": "KC_NET_DUT"})
    msp.add_line((ox, oy + ol), (ox + ow, oy), dxfattribs={"layer": "KC_NET_DUT"})
    add_text(msp, "LỖ MỞ SÀN", ox + ow * 0.5, oy + ol * 0.5, height=paper_h("sub_note", sc), layer="KC_TEXT", bold=True)

    # 2 thanh gia cường song song mỗi mép (4 mép, neo vượt góc anc)
    for off in (45.0, 95.0):
        msp.add_lwpolyline([(ox - anc, oy - off), (ox + ow + anc, oy - off)], dxfattribs={"layer": "KC_THEP_CHU", "const_width": 10.0})
        msp.add_lwpolyline([(ox - anc, oy + ol + off), (ox + ow + anc, oy + ol + off)], dxfattribs={"layer": "KC_THEP_CHU", "const_width": 10.0})
        msp.add_lwpolyline([(ox - off, oy - anc), (ox - off, oy + ol + anc)], dxfattribs={"layer": "KC_THEP_CHU", "const_width": 10.0})
        msp.add_lwpolyline([(ox + ow + off, oy - anc), (ox + ow + off, oy + ol + anc)], dxfattribs={"layer": "KC_THEP_CHU", "const_width": 10.0})

    # 2 thanh xiên 45° tại 4 góc chống nứt tập trung ứng suất
    d45 = 260.0
    corners = [
        ((ox - d45, oy + 70.0), (ox + 70.0, oy - d45)),
        ((ox + ow - 70.0, oy - d45), (ox + ow + d45, oy + 70.0)),
        ((ox - d45, oy + ol - 70.0), (ox + 70.0, oy + ol + d45)),
        ((ox + ow - 70.0, oy + ol + d45), (ox + ow + d45, oy + ol - 70.0)),
    ]
    for p1, p2 in corners:
        msp.add_lwpolyline([p1, p2], dxfattribs={"layer": "KC_THEP_DAI", "const_width": 10.0})

    add_linear_dim(doc, msp, (ox, oy), (ox + ow, oy), base=(ox + ow * 0.5, oy - anc - 230.0), scale=sc, angle=0.0, text_override=str(op.width_mm))
    add_linear_dim(doc, msp, (ox, oy), (ox, oy + ol), base=(ox - anc - 230.0, oy + ol * 0.5), scale=sc, angle=90.0, text_override=str(op.length_mm))

    add_rebar_leader(msp, ox + ow + 70.0, oy + ol * 0.72, ox + ow + anc + 240.0, oy + ol + 180.0, "G1", f"THÉP MÉP: {op.edge_rebar_label} (NEO La≥{op.anchor_len_mm})", float(sc), anchor_style="tick45")
    add_rebar_leader(msp, ox + ow + 90.0, oy + ol + 90.0, ox + ow + anc + 240.0, oy + ol * 0.45, "G2", f"THÉP GÓC: {op.diag_rebar_label}", float(sc), anchor_style="tick45")

    add_text(
        msp,
        f"3. GIA CƯỜNG LỖ MỞ SÀN ({op.label}: {op.width_mm}x{op.length_mm})",
        ox + ow * 0.5 + 320.0,
        oy - anc - 440.0,
        height=paper_h("sub_note", sc) * 1.1,
        layer="KC_TEXT",
        bold=True,
    )


def _draw_corner_or_joint_detail(
    doc: Any,
    msp: Any,
    ox: float,
    oy: float,
    cj: BasementCornerOrJointSpec,
    sc: int = 25,
) -> None:
    """Ô 4 (Dưới phải): Góc Vách Hầm – Bản đáy – PVC Waterstop (+300 mm) hoặc Nút khung Dầm–Cột biên."""
    if cj.mode == "basement":
        tw = max(220.0, float(cj.wall_thick_mm))
        tb = max(250.0, float(cj.slab_thick_mm))
        h_wall = 1350.0
        l_slab = 1550.0
        # BT lót + Bản đáy + Vách hầm
        add_rect(msp, ox - 120.0, oy - 100.0, ox + l_slab, oy, layer="KC_NET_THAY")
        add_pattern_rect(msp, ox - 120.0, oy - 100.0, ox + l_slab, oy, pattern_name="AR-CONC", pattern_scale=sc * 0.35, layer="KC_HATCH")
        msp.add_lwpolyline(
            [(ox, oy), (ox + l_slab, oy), (ox + l_slab, oy + tb), (ox + tw, oy + tb), (ox + tw, oy + tb + h_wall), (ox, oy + tb + h_wall), (ox, oy)],
            dxfattribs={"layer": "KC_NET_CAT"},
        )
        insert_breakline(msp, ox + tw * 0.5, oy + tb + h_wall, tw + 120.0, float(sc), rotation=90.0)
        insert_breakline(msp, ox + l_slab, oy + tb * 0.5, tb + 120.0, float(sc), rotation=0.0)

        # Thép chữ L neo góc vách-đáy 2 lớp (ngoài & trong)
        msp.add_lwpolyline([(ox + 40.0, oy + tb + h_wall - 40.0), (ox + 40.0, oy + 45.0), (ox + l_slab - 40.0, oy + 45.0)], dxfattribs={"layer": "KC_THEP_CHU", "const_width": 11.0})
        msp.add_lwpolyline([(ox + tw - 40.0, oy + tb + h_wall - 40.0), (ox + tw - 40.0, oy + tb - 45.0), (ox + l_slab - 40.0, oy + tb - 45.0)], dxfattribs={"layer": "KC_THEP_CHU", "const_width": 11.0})

        # Mạch ngừng +300mm + Băng cản nước PVC Waterstop chính giữa vách
        y_ws = oy + tb + float(cj.waterstop_height_mm)
        msp.add_line((ox - 30.0, y_ws), (ox + tw + 30.0, y_ws), dxfattribs={"layer": "KC_NET_DUT"})
        msp.add_lwpolyline([(ox + tw * 0.5, y_ws - 100.0), (ox + tw * 0.5, y_ws + 100.0)], dxfattribs={"layer": "KC_THEP_DAI", "const_width": 18.0})

        insert_elevation_mark(msp, ox + tw + 90.0, oy + tb, "MẶT BẢN ĐÁY", float(sc))
        add_linear_dim(doc, msp, (ox, oy + tb), (ox, y_ws), base=(ox - 190.0, 0.5 * (oy + tb + y_ws)), scale=sc, angle=90.0, text_override=str(cj.waterstop_height_mm))
        add_linear_dim(doc, msp, (ox, oy), (ox + tw, oy), base=(ox + tw * 0.5, oy - 220.0), scale=sc, angle=0.0, text_override=str(cj.wall_thick_mm))

        add_rebar_leader(msp, ox + tw * 0.5, y_ws + 35.0, ox + tw + 420.0, y_ws + 360.0, "W1", f"PVC WATERSTOP V200 TẠI MẠCH NGỪNG +{cj.waterstop_height_mm}", float(sc), anchor_style="dot")
        add_rebar_leader(msp, ox + tw - 40.0, oy + tb + 680.0, ox + tw + 420.0, oy + tb + 740.0, "W2", f"VÁCH D{cj.wall_thick_mm}: {cj.wall_rebar_label} | NEO GÓC ≥ {cj.corner_anchor_mm}", float(sc), anchor_style="tick45")
        add_rebar_leader(msp, ox + l_slab * 0.62, oy + tb - 45.0, ox + tw + 420.0, oy + tb + 120.0, "W3", f"BẢN ĐÁY D{cj.slab_thick_mm}: {cj.slab_rebar_label} ({cj.waterproof_grade})", float(sc), anchor_style="tick45")
        add_text(msp, f"4. {cj.title} (TL 1/25)", ox + 760.0, oy - 420.0, height=paper_h("sub_note", sc) * 1.1, layer="KC_TEXT", bold=True)
    else:
        # Chi tiết Nút khung Dầm – Cột biên (neo móc 90° thép trên xuống chân cột biên)
        cw = max(250.0, float(cj.col_h_mm))
        bh = max(350.0, float(cj.beam_h_mm))
        y_bm_bot = oy + 520.0
        y_bm_top = y_bm_bot + bh
        l_bm = 1350.0

        # Cột biên & đầu dầm
        add_rect(msp, ox, oy, ox + cw, y_bm_top + 480.0, layer="KC_NET_CAT")
        add_rect(msp, ox + cw, y_bm_bot, ox + cw + l_bm, y_bm_top, layer="KC_NET_CAT")
        insert_breakline(msp, ox + cw * 0.5, oy, cw + 120.0, float(sc), rotation=90.0)
        insert_breakline(msp, ox + cw * 0.5, y_bm_top + 480.0, cw + 120.0, float(sc), rotation=90.0)
        insert_breakline(msp, ox + cw + l_bm, 0.5 * (y_bm_bot + y_bm_top), bh + 120.0, float(sc), rotation=0.0)

        # Thép dọc cột biên
        msp.add_line((ox + 35.0, oy + 30.0), (ox + 35.0, y_bm_top + 440.0), dxfattribs={"layer": "KC_THEP_CHU"})
        msp.add_line((ox + cw - 35.0, oy + 30.0), (ox + cw - 35.0, y_bm_top + 440.0), dxfattribs={"layer": "KC_THEP_CHU"})
        # Thép chủ trên dầm neo qua cột biên và bẻ móc 90° xuống >= 15d
        msp.add_lwpolyline([(ox + cw + l_bm - 30.0, y_bm_top - 40.0), (ox + 50.0, y_bm_top - 40.0), (ox + 50.0, y_bm_bot - 160.0)], dxfattribs={"layer": "KC_THEP_CHU", "const_width": 12.0})
        # Thép chủ dưới dầm neo vào cột biên bẻ móc lên
        msp.add_lwpolyline([(ox + cw + l_bm - 30.0, y_bm_bot + 40.0), (ox + 68.0, y_bm_bot + 40.0), (ox + 68.0, y_bm_top - 90.0)], dxfattribs={"layer": "KC_THEP_CHU", "const_width": 11.0})
        # Đai trong lõi nút khung
        for k in range(4):
            yj = y_bm_bot + 70.0 + k * (bh - 140.0) / 3.0
            msp.add_line((ox + 35.0, yj), (ox + cw - 35.0, yj), dxfattribs={"layer": "KC_THEP_DAI"})

        add_linear_dim(doc, msp, (ox, y_bm_bot), (ox, y_bm_top), base=(ox - 180.0, 0.5 * (y_bm_bot + y_bm_top)), scale=sc, angle=90.0, text_override=str(cj.beam_h_mm))
        add_linear_dim(doc, msp, (ox, oy), (ox + cw, oy), base=(ox + cw * 0.5, oy - 190.0), scale=sc, angle=0.0, text_override=str(cj.col_h_mm))

        add_rebar_leader(msp, ox + cw + 420.0, y_bm_top - 40.0, ox + cw + 640.0, y_bm_top + 280.0, "N1", f"THÉP TRÊN {cj.top_rebar_label} NEO BẺ XUỐNG ≥ {cj.corner_anchor_mm}", float(sc), anchor_style="tick45")
        add_rebar_leader(msp, ox + cw + 420.0, y_bm_bot + 40.0, ox + cw + 640.0, y_bm_bot - 160.0, "N2", f"THÉP DƯỚI {cj.bot_rebar_label} NEO QUA TRỤC CỘT", float(sc), anchor_style="tick45")
        add_rebar_leader(msp, ox + cw * 0.5, 0.5 * (y_bm_bot + y_bm_top), ox + cw + 640.0, y_bm_top + 70.0, "N3", f"ĐAI LÕI NÚT: {cj.joint_stirrup_label}", float(sc), anchor_style="dot")
        add_text(msp, f"4. {cj.title} (TL 1/25)", ox + 780.0, oy - 380.0, height=paper_h("sub_note", sc) * 1.1, layer="KC_TEXT", bold=True)


def draw_complex_details_sheet(
    doc: Any,
    sheet_manager: A3SheetManager,
    info: ProjectInfo,
    results: ProjectResults,
    sheet_code: str = "KC-18",
    bundle: ComplexDetailingBundle | None = None,
) -> SheetSlot:
    """Dựng tờ A3 Chi tiết Cấu tạo Phức tạp (TL 1/25) chuẩn TCVN 5574:2018 & TCVN 6084:2012."""
    sc = 25
    spec = bundle or build_complex_detailing_specs(info, results)
    slot = sheet_manager.allocate_sheet(
        sheet_code=sheet_code,
        sheet_title="CHI TIẾT CẤU TẠO PHỨC TẠP (MÓNG LỆCH TÂM - NỐI CỘT - LỖ MỞ SÀN)",
        scale=sc,
    )
    msp = doc.modelspace()

    # Chia 4 ô thoáng trên vùng vẽ A3 (9925 x 6225 mm ở TL 1/25)
    _draw_strap_beam_detail(doc, msp, slot.draw_x0 + 480.0, slot.draw_y1 - 2200.0, spec.strap_beam, sc=sc)
    _draw_column_splice_detail(doc, msp, slot.draw_x0 + 5750.0, slot.draw_y1 - 2450.0, spec.column_splice, sc=sc)
    _draw_slab_opening_detail(doc, msp, slot.draw_x0 + 950.0, slot.draw_y0 + 1080.0, spec.openings[0], sc=sc)
    if spec.corner_or_joint is not None:
        _draw_corner_or_joint_detail(doc, msp, slot.draw_x0 + 5650.0, slot.draw_y0 + 920.0, spec.corner_or_joint, sc=sc)

    return slot


def export_complex_details_dxf_bytes(
    info: ProjectInfo,
    results: ProjectResults,
    sheet_code: str = "KC-CT",
) -> bytes:
    """Xuất riêng tờ A3 Chi tiết Cấu tạo Phức tạp sang bytes .dxf."""
    doc = create_standard_dxf_doc(scales=(1, 25, 50))
    mgr = A3SheetManager(doc, info=info)
    draw_complex_details_sheet(doc, mgr, info, results, sheet_code=sheet_code)
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue().encode("utf-8")
