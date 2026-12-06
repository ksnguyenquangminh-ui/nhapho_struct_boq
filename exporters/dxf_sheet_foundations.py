"""Bộ dựng tờ bản vẽ AutoCAD (.dxf) chuẩn thi công cho Phần Móng (mbt1.pdf & m.pdf):

- Tờ Mặt bằng Móng – Giằng móng – Đà kiềng (TL 1/50, 3 hàng Dim _ARCHTICK, cọc tim chữ thập, cột SOLID, kèm MC Gối & Nhịp Đà kiềng TL 1/25).
- Các tờ Chi tiết từng loại Móng M1, M2... (TL 1/25, ghép cặp Mặt bằng + Mặt cắt: BT lót 100 hatch AR-CONC, cọc ngàm 100 + râu loe nét đứt, thép lưới đáy/trên 01..04, cổ cột + đoạn nối 650, cao độ BLK_CAODO).
"""

from __future__ import annotations

import io
import logging
from typing import (
    Any,
    List,
    Optional,
    Tuple,
)

from ezdxf.enums import TextEntityAlignment

from core.cad.plan_detailing_specs import (
    FoundationPlanSheetSpec,
    FoundationTypeSpec,
    TieBeamSectionSpec,
    build_foundation_plan_spec,
)
from exporters.cad_standards import (
    A3SheetManager,
    SheetSlot,
    add_dim_chain,
    add_filled_dot,
    add_linear_dim,
    add_pattern_rect,
    add_rebar_leader,
    add_rect,
    add_solid_rect,
    add_text,
    create_standard_dxf_doc,
    insert_axis_bubble,
    insert_breakline,
    insert_elevation_mark,
    paper_h,
    recommend_plan_scale,
    resolve_vertical_label_collisions,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults

logger = logging.getLogger(__name__)


# ==============================================================================
# 1. MẶT CẮT GỐI & NHỊP ĐÀ KIỀNG TL 1/25 (ĐẶT PHÍA DƯỚI MẶT BẰNG mbt1.pdf)
# ==============================================================================
def _draw_tie_beam_section_scaled_dxf(
    doc: Any,
    msp: Any,
    ox: float,
    oy: float,
    sec: TieBeamSectionSpec,
    sheet_scale: int,
    section_scale: int = 25,
) -> float:
    f = float(sheet_scale) / float(section_scale)
    bw = float(sec.b_mm) * f
    bh = float(sec.h_mm) * f
    cov = 35.0 * f

    add_rect(msp, ox, oy, ox + bw, oy + bh, layer="KC_NET_CAT")
    add_rect(msp, ox + cov, oy + cov, ox + bw - cov, oy + bh - cov, layer="KC_THEP_DAI")

    # Vẽ chấm thép hàng trên & hàng dưới
    r_dot = max(7.0, float(sec.top_diam_mm) * 0.52) * f
    for n_b, y_b in ((sec.top_count, oy + bh - cov - r_dot), (sec.bot_count, oy + cov + r_dot)):
        n_eff = max(2, int(n_b))
        xs = [ox + cov + r_dot + i * (bw - 2.0 * (cov + r_dot)) / (n_eff - 1) for i in range(n_eff)]
        for xb in xs:
            add_filled_dot(msp, xb, y_b, radius=r_dot, layer="KC_THEP_CHU", color=1)

    # Cao độ mặt đà kiềng (-0.050 / -0.100) + Dim thật b x h
    insert_elevation_mark(msp, ox + bw + 1.2 * sheet_scale, oy + bh, f"{sec.elevation_m:+.3f}", float(sheet_scale))
    add_linear_dim(
        doc, msp, (ox, oy), (ox + bw, oy),
        base=(ox + bw * 0.5, oy - 3.8 * sheet_scale),
        scale=sheet_scale, angle=0.0, text_override=str(sec.b_mm),
    )
    add_linear_dim(
        doc, msp, (ox, oy), (ox, oy + bh),
        base=(ox - 3.8 * sheet_scale, oy + bh * 0.5),
        scale=sheet_scale, angle=90.0, text_override=str(sec.h_mm),
    )

    th = paper_h("rebar_note", sheet_scale)
    add_text(msp, f"{sec.top_count}Ø{sec.top_diam_mm}", ox + bw * 0.5, oy + bh + 3.2 * sheet_scale, height=th, layer="KC_TEXT", bold=True)
    add_text(msp, sec.stirrup_label, ox + bw + 2.0 * sheet_scale, oy + bh * 0.45, height=th, layer="KC_TEXT", align=TextEntityAlignment.MIDDLE_LEFT)
    add_text(msp, f"{sec.bot_count}Ø{sec.bot_diam_mm}", ox + bw * 0.5, oy - 7.0 * sheet_scale, height=th, layer="KC_TEXT", bold=True)
    add_text(msp, sec.title, ox + bw * 0.5, oy - 11.2 * sheet_scale, height=paper_h("sub_note", sheet_scale) * 1.05, layer="KC_TEXT", bold=True)
    add_text(msp, f"TL : 1/{section_scale}", ox + bw * 0.5, oy - 14.2 * sheet_scale, height=th * 0.9, layer="KC_TEXT")
    return ox + bw + 16.0 * sheet_scale


# ==============================================================================
# 2. TỜ MẶT BẰNG MÓNG – GIẰNG MÓNG – ĐÀ KIỀNG (CHUẨN mbt1.pdf)
# ==============================================================================
def draw_foundation_plan_sheet(
    doc: Any,
    sheet_manager: A3SheetManager,
    info: ProjectInfo,
    results: ProjectResults,
    sheet_code: str = "KC-02",
) -> Tuple[SheetSlot, FoundationPlanSheetSpec]:
    """Dựng tờ A3 Mặt bằng Móng – Giằng móng – Đà kiềng + Mặt cắt Gối/Nhịp Đà kiềng (chuẩn mbt1.pdf)."""
    spec = build_foundation_plan_spec(info, results)
    msp = doc.modelspace()

    plan_w = spec.x_coords_mm[-1] if spec.x_coords_mm else 4000.0
    plan_l = spec.y_coords_mm[-1] if spec.y_coords_mm else 12000.0
    rotate_plan = plan_l > plan_w * 1.15
    disp_w = plan_l if rotate_plan else plan_w
    disp_h = plan_w if rotate_plan else plan_l

    sc = recommend_plan_scale(disp_w, disp_h * 2.25, margin_mm=4200.0)
    slot = sheet_manager.allocate_sheet(
        sheet_code=sheet_code,
        sheet_title="MẶT BẰNG MÓNG - GIẰNG MÓNG - ĐÀ KIỀNG",
        scale=sc,
        scale_text=f"1/{sc} - 1/25",
    )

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

    # 2. Vẽ Giằng móng (GM) & Đà kiềng (DK) 2 nét đúng bề rộng
    th_sm = paper_h("rebar_note", sc) * 0.85
    for tb in spec.tie_beams:
        p0 = _tx(tb.x0_mm, tb.y0_mm)
        p1 = _tx(tb.x1_mm, tb.y1_mm)
        rx0, rx1 = min(p0[0], p1[0]), max(p0[0], p1[0])
        ry0, ry1 = min(p0[1], p1[1]), max(p0[1], p1[1])
        add_rect(msp, rx0, ry0, rx1, ry1, layer="KC_NET_THAY")
        is_h_disp = (rx1 - rx0) >= (ry1 - ry0)
        lbl = f"{tb.name}({tb.b_mm}x{tb.h_mm})"
        if is_h_disp:
            add_text(msp, lbl, 0.5 * (rx0 + rx1), ry1 + 2.2 * sc, height=th_sm, layer="KC_TEXT")
        else:
            add_text(msp, lbl, rx0 - 2.2 * sc, 0.5 * (ry0 + ry1), height=th_sm, layer="KC_TEXT", rotation=90.0)

    # 3. Vẽ Đài móng, Cọc vuông có tim chữ thập & Cột tô đặc KC_COT_SOLID
    edge_h_pts = [0.0, disp_w]
    edge_v_pts = [0.0, disp_h]
    for inst in spec.instances:
        p0 = _tx(inst.x0_mm, inst.y0_mm)
        p1 = _tx(inst.x1_mm, inst.y1_mm)
        fx0, fx1 = min(p0[0], p1[0]), max(p0[0], p1[0])
        fy0, fy1 = min(p0[1], p1[1]), max(p0[1], p1[1])
        add_rect(msp, fx0, fy0, fx1, fy1, layer="KC_NET_CAT")
        edge_h_pts.extend([fx0 - ox, fx1 - ox])
        edge_v_pts.extend([fy0 - oy, fy1 - oy])

        # Cọc vuông + tim chữ thập (nếu là móng cọc)
        if inst.pile_centers_mm and inst.pile_section_mm > 0:
            hp = float(inst.pile_section_mm) * 0.5
            cross = hp + 120.0
            for (px_m, py_m) in inst.pile_centers_mm:
                pc = _tx(px_m, py_m)
                add_rect(msp, pc[0] - hp, pc[1] - hp, pc[0] + hp, pc[1] + hp, layer="KC_NET_THAY")
                msp.add_line((pc[0] - cross, pc[1]), (pc[0] + cross, pc[1]), dxfattribs={"layer": "KC_TRUC"})
                msp.add_line((pc[0], pc[1] - cross), (pc[0], pc[1] + cross), dxfattribs={"layer": "KC_TRUC"})

        # Cột tô đen SOLID
        c0 = _tx(inst.col_x0_mm, inst.col_y0_mm)
        c1 = _tx(inst.col_x1_mm, inst.col_y1_mm)
        cx0, cx1 = min(c0[0], c1[0]), max(c0[0], c1[0])
        cy0, cy1 = min(c0[1], c1[1]), max(c0[1], c1[1])
        add_solid_rect(msp, cx0, cy0, cx1, cy1, layer="KC_COT_SOLID", color=7)

        # Nhãn đài móng M1(1100x2300)
        add_text(
            msp,
            f"{inst.type_code}({inst.B_mm}x{inst.L_mm})",
            0.5 * (fx0 + fx1),
            fy1 + 2.4 * sc if (fy1 - oy) > disp_h * 0.5 else fy0 - 2.4 * sc,
            height=th_sm,
            layer="KC_TEXT",
            bold=True,
        )

    # 4. 3 hàng Dim chuẩn mbt1.pdf (hàng 1: mép đài/cột, hàng 2: tim trục, hàng 3: tổng)
    clean_h = sorted({round(v, 0) for v in edge_h_pts if -1000.0 <= v <= disp_w + 1000.0})
    add_dim_chain(doc, msp, [ox + v for v in clean_h], ref_coord=oy + disp_h, dim_line_coord=oy + disp_h + 6.0 * sc, scale=sc, orientation="H")
    add_dim_chain(doc, msp, [ox + v for v in h_coords], ref_coord=oy + disp_h, dim_line_coord=oy + disp_h + 12.0 * sc, scale=sc, orientation="H")
    add_linear_dim(doc, msp, (ox, oy + disp_h), (ox + disp_w, oy + disp_h), base=(ox + disp_w * 0.5, oy + disp_h + 17.5 * sc), scale=sc, angle=0.0)

    clean_v = sorted({round(v, 0) for v in edge_v_pts if -1000.0 <= v <= disp_h + 1000.0})
    add_dim_chain(doc, msp, [oy + v for v in clean_v], ref_coord=ox + disp_w, dim_line_coord=ox + disp_w + 6.5 * sc, scale=sc, orientation="V")
    add_linear_dim(doc, msp, (ox + disp_w, oy), (ox + disp_w, oy + disp_h), base=(ox + disp_w + 12.5 * sc, oy + disp_h * 0.5), scale=sc, angle=90.0)

    add_text(msp, "MẶT BẰNG BỐ TRÍ MÓNG - GIẰNG MÓNG - ĐÀ KIỀNG", ox + disp_w * 0.5, oy - 31.0 * sc, height=paper_h("title", sc), layer="KC_TEXT", bold=True)
    add_text(msp, f"TL : 1/{sc}", ox + disp_w * 0.5, oy - 36.0 * sc, height=paper_h("rebar_note", sc), layer="KC_TEXT")

    # 5. Hàng ngang Mặt cắt Gối & Nhịp Đà kiềng TL 1/25 đặt phía dưới mặt bằng
    if spec.tie_beam_sections:
        sec_y = slot.draw_y0 + 22.0 * sc
        n_tb = min(4, len(spec.tie_beam_sections))
        step_x = min(88.0 * sc, (slot.draw_w - 24.0 * sc) / max(1, n_tb))
        cur_sx = slot.draw_x0 + 18.0 * sc
        for tb_sec in spec.tie_beam_sections[:4]:
            _draw_tie_beam_section_scaled_dxf(doc, msp, cur_sx, sec_y, tb_sec, sheet_scale=sc, section_scale=25)
            cur_sx += step_x

    return slot, spec


# ==============================================================================
# 3. CÁC TỜ CHI TIẾT TỪNG LOẠI MÓNG TL 1/25 (CHUẨN m.pdf: GHÉP CẶP MB + MC)
# ==============================================================================
def _draw_single_foundation_pair_dxf(
    doc: Any,
    msp: Any,
    ox: float,
    oy: float,
    ft: FoundationTypeSpec,
    scale: int = 25,
) -> float:
    """Vẽ 1 cặp Mặt bằng (trái) + Mặt cắt đứng (phải) chi tiết Móng TL 1/25 chuẩn m.pdf."""
    sc = int(scale)
    L = float(ft.L_mm)
    B = float(ft.B_mm)
    H = float(ft.H_mm)
    lt = float(ft.lean_thick_mm)
    le = float(ft.lean_extend_mm)
    is_pile = "cọc" in ft.foundation_type.lower() and ft.pile_count > 0

    # --- A. MẶT BẰNG MÓNG (trái) ---
    add_rect(msp, ox - le, oy - le, ox + L + le, oy + B + le, layer="KC_NET_THAY")
    add_rect(msp, ox, oy, ox + L, oy + B, layer="KC_NET_CAT")
    cx, cy = ox + L * 0.5, oy + B * 0.5

    # Cọc có tim chữ thập (nếu móng cọc) hoặc nét vát chóp (móng đơn)
    if is_pile:
        hp = float(ft.pile_section_mm) * 0.5
        cross = hp + 100.0
        for (px, py) in ft.pile_offsets_mm:
            pcx, pcy = cx + px, cy + py
            add_rect(msp, pcx - hp, pcy - hp, pcx + hp, pcy + hp, layer="KC_NET_THAY")
            msp.add_line((pcx - cross, pcy), (pcx + cross, pcy), dxfattribs={"layer": "KC_TRUC"})
            msp.add_line((pcx, pcy - cross), (pcx, pcy + cross), dxfattribs={"layer": "KC_TRUC"})
    else:
        cb, ch = float(ft.col_b_mm), float(ft.col_h_mm)
        for gx, gy, kcx, kcy in (
            (ox, oy, cx - cb * 0.5, cy - ch * 0.5),
            (ox + L, oy, cx + cb * 0.5, cy - ch * 0.5),
            (ox, oy + B, cx - cb * 0.5, cy + ch * 0.5),
            (ox + L, oy + B, cx + cb * 0.5, cy + ch * 0.5),
        ):
            msp.add_line((gx, gy), (kcx, kcy), dxfattribs={"layer": "KC_NET_THAY"})

    # Cổ cột trên mặt bằng + chấm thép cột
    cb, ch = float(ft.col_b_mm), float(ft.col_h_mm)
    add_rect(msp, cx - cb * 0.5, cy - ch * 0.5, cx + cb * 0.5, cy + ch * 0.5, layer="KC_NET_CAT")
    add_rect(msp, cx - cb * 0.5 + 28.0, cy - ch * 0.5 + 28.0, cx + cb * 0.5 - 28.0, cy + ch * 0.5 - 28.0, layer="KC_THEP_DAI")
    for dx_c in (-cb * 0.5 + 38.0, cb * 0.5 - 38.0):
        for dy_c in (-ch * 0.5 + 38.0, ch * 0.5 - 38.0):
            add_filled_dot(msp, cx + dx_c, cy + dy_c, radius=9.0, layer="KC_THEP_CHU", color=1)

    # Thanh lưới thép đáy phương X (01) & Y (02) trên mặt bằng
    cov_f = 60.0
    msp.add_lwpolyline([(ox + cov_f, oy + B * 0.28 + 110.0), (ox + cov_f, oy + B * 0.28), (ox + L - cov_f, oy + B * 0.28), (ox + L - cov_f, oy + B * 0.28 + 110.0)], dxfattribs={"layer": "KC_THEP_CHU", "const_width": 10.0})
    msp.add_lwpolyline([(ox + L * 0.24 + 110.0, oy + cov_f), (ox + L * 0.24, oy + cov_f), (ox + L * 0.24, oy + B - cov_f), (ox + L * 0.24 + 110.0, oy + B - cov_f)], dxfattribs={"layer": "KC_THEP_CHU", "const_width": 10.0})
    add_rebar_leader(msp, cx + L * 0.15, oy + B * 0.28, cx + L * 0.20, oy + B * 0.28 + 150.0, "01", ft.bot_rebar_x_label, float(sc), anchor_style="tick45")
    add_rebar_leader(msp, ox + L * 0.24, cy + B * 0.10, ox + L * 0.24 + 180.0, cy + B * 0.20, "02", ft.bot_rebar_y_label, float(sc), anchor_style="tick45")

    # Dim Mặt bằng móng (gồm BT lót 100 + kích thước đài L, B)
    add_dim_chain(doc, msp, [ox - le, ox, ox + L, ox + L + le], ref_coord=oy - le, dim_line_coord=oy - le - 220.0, scale=sc, orientation="H")
    add_linear_dim(doc, msp, (ox, oy), (ox + L, oy), base=(cx, oy - le - 390.0), scale=sc, angle=0.0)
    add_dim_chain(doc, msp, [oy - le, oy, oy + B, oy + B + le], ref_coord=ox - le, dim_line_coord=ox - le - 220.0, scale=sc, orientation="V")
    add_linear_dim(doc, msp, (ox, oy), (ox, oy + B), base=(ox - le - 390.0, cy), scale=sc, angle=90.0)

    add_text(msp, f"MẶT BẰNG BỐ TRÍ THÉP MÓNG {ft.type_code} ({ft.B_mm}x{ft.L_mm})", cx, oy - le - 590.0, height=paper_h("sub_note", sc) * 1.15, layer="KC_TEXT", bold=True)
    add_text(msp, f"TL : 1/{sc}", cx, oy - le - 690.0, height=paper_h("rebar_note", sc), layer="KC_TEXT")

    # --- B. MẶT CẮT ĐỨNG MÓNG (đặt ngay bên phải) ---
    sx = ox + L + 980.0
    sy = oy + 120.0
    scx = sx + L * 0.5
    neck_draw = min(900.0, max(520.0, float(ft.neck_height_mm)))
    y_gnd = sy + H + max(180.0, neck_draw * 0.35)
    y_splice_top = y_gnd + float(ft.splice_zone_mm)

    # 1. BT lót dày 100mm tô Hatch AR-CONC
    add_rect(msp, sx - le, sy - lt, sx + L + le, sy, layer="KC_NET_THAY")
    add_pattern_rect(msp, sx - le, sy - lt, sx + L + le, sy, pattern_name="AR-CONC", pattern_scale=sc * 0.35, layer="KC_HATCH")

    # 2. Thân đài móng & Cổ cột
    add_rect(msp, sx, sy, sx + L, sy + H, layer="KC_NET_CAT")
    add_rect(msp, scx - cb * 0.5, sy + H, scx + cb * 0.5, y_splice_top, layer="KC_NET_CAT")
    insert_breakline(msp, scx, y_splice_top, cb + 160.0, float(sc), rotation=90.0)

    # 3. Cọc BTCT ngàm đài H=100 + râu cọc loe nét đứt (chuẩn m.pdf)
    if is_pile:
        hp = float(ft.pile_section_mm) * 0.5
        unique_px = sorted({round(px, 0) for (px, _py) in ft.pile_offsets_mm}) or [-min(L * 0.28, 375.0), min(L * 0.28, 375.0)]
        for px in unique_px:
            pcx = scx + px
            add_rect(msp, pcx - hp, sy - 420.0, pcx + hp, sy + float(ft.pile_embed_mm), layer="KC_NET_THAY")
            insert_breakline(msp, pcx, sy - 420.0, float(ft.pile_section_mm) + 120.0, float(sc), rotation=90.0)
            # Râu cọc loe lên mặt trên đài (nét đứt KC_NET_DUT giống m.pdf)
            msp.add_line((pcx - hp * 0.65, sy + float(ft.pile_embed_mm)), (pcx - hp * 1.35, sy + H - 75.0), dxfattribs={"layer": "KC_NET_DUT"})
            msp.add_line((pcx + hp * 0.65, sy + float(ft.pile_embed_mm)), (pcx + hp * 1.35, sy + H - 75.0), dxfattribs={"layer": "KC_NET_DUT"})
        add_text(msp, f"CỌC BTCT NEO VÀO ĐÀI MÓNG H={ft.pile_embed_mm}", scx, sy - 540.0, height=paper_h("rebar_note", sc) * 0.9, layer="KC_TEXT")

    # 4. Thép lưới đáy (01, 02) & Thép lớp trên (03, 04)
    y_bot_bar = sy + (130.0 if is_pile else 75.0)
    y_top_bar = sy + H - 65.0
    msp.add_lwpolyline([(sx + 55.0, y_bot_bar + 200.0), (sx + 55.0, y_bot_bar), (sx + L - 55.0, y_bot_bar), (sx + L - 55.0, y_bot_bar + 200.0)], dxfattribs={"layer": "KC_THEP_CHU", "const_width": 11.0})
    n_dots = max(5, min(11, int(round(L / 160.0))))
    for k in range(n_dots):
        xd = sx + 95.0 + k * (L - 190.0) / max(1, n_dots - 1)
        add_filled_dot(msp, xd, y_bot_bar + 22.0, radius=8.5, layer="KC_THEP_CHU", color=1)

    if is_pile:
        msp.add_lwpolyline([(sx + 65.0, y_top_bar - 180.0), (sx + 65.0, y_top_bar), (sx + L - 65.0, y_top_bar), (sx + L - 65.0, y_top_bar - 180.0)], dxfattribs={"layer": "KC_THEP_CHU", "const_width": 9.0})
        for k in range(n_dots):
            xd = sx + 95.0 + k * (L - 190.0) / max(1, n_dots - 1)
            add_filled_dot(msp, xd, y_top_bar - 22.0, radius=7.5, layer="KC_THEP_CHU", color=1)

    # 5. Thép cổ cột & đai đoạn nối thép 650mm
    msp.add_lwpolyline([(scx - cb * 0.5 - 220.0, y_bot_bar + 32.0), (scx - cb * 0.5 + 36.0, y_bot_bar + 32.0), (scx - cb * 0.5 + 36.0, y_splice_top + 120.0)], dxfattribs={"layer": "KC_THEP_CHU", "const_width": 11.0})
    msp.add_lwpolyline([(scx + cb * 0.5 + 220.0, y_bot_bar + 32.0), (scx + cb * 0.5 - 36.0, y_bot_bar + 32.0), (scx + cb * 0.5 - 36.0, y_splice_top + 120.0)], dxfattribs={"layer": "KC_THEP_CHU", "const_width": 11.0})
    yc_st = sy + H + 50.0
    while yc_st <= y_splice_top - 40.0:
        msp.add_line((scx - cb * 0.5 + 36.0, yc_st), (scx + cb * 0.5 - 36.0, yc_st), dxfattribs={"layer": "KC_THEP_DAI"})
        yc_st += 130.0

    # 6. Đường cao độ Đáy móng & Sàn trệt (BLK_CAODO) + Dim chiều cao H, BT lót 100, đoạn nối 650
    msp.add_line((sx - 240.0, sy), (sx + L + 340.0, sy), dxfattribs={"layer": "KC_TRUC"})
    msp.add_line((sx - 240.0, y_gnd), (sx + L + 340.0, y_gnd), dxfattribs={"layer": "KC_TRUC"})
    insert_elevation_mark(msp, sx + L + 160.0, sy, f"{ft.elev_bottom_m:+.3f} (ĐÁY MÓNG)", float(sc))
    insert_elevation_mark(msp, sx + L + 160.0, y_gnd, f"{ft.elev_ground_m:+.3f} (SÀN TRỆT)", float(sc))

    add_dim_chain(doc, msp, [sy - lt, sy, sy + H, y_gnd, y_splice_top], ref_coord=sx - le, dim_line_coord=sx - le - 240.0, scale=sc, orientation="V")
    add_text(msp, f"VỊ TRÍ ĐOẠN NỐI THÉP ({ft.splice_zone_mm}) {ft.col_stirrup_label}", scx + cb * 0.5 + 160.0, 0.5 * (y_gnd + y_splice_top), height=paper_h("rebar_note", sc) * 0.9, layer="KC_TEXT", align=TextEntityAlignment.MIDDLE_LEFT)

    # 7. Cụm leader chống đè các thanh 01..05 bên phải mặt cắt
    leaders = [
        (y_bot_bar, sx + L * 0.72, "01", ft.bot_rebar_x_label),
        (y_bot_bar + 22.0, sx + L * 0.62, "02", ft.bot_rebar_y_label),
    ]
    if is_pile:
        leaders.extend([
            (y_top_bar, sx + L * 0.72, "03", ft.top_rebar_x_label),
            (y_top_bar - 22.0, sx + L * 0.62, "04", ft.top_rebar_y_label),
        ])
    leaders.append((y_gnd + 220.0, scx + cb * 0.5 - 36.0, "05", f"{ft.col_rebar_count}Ø{ft.col_rebar_diam_mm}"))
    ys_res = resolve_vertical_label_collisions([it[0] for it in leaders], text_height=paper_h("rebar_note", sc), min_gap_factor=2.6)
    for (yb_p, xb_p, mk, txt), yt in zip(leaders, ys_res):
        add_rebar_leader(msp, xb_p, yb_p, sx + L + 280.0, yt, mk, txt, float(sc))

    add_text(msp, f"MẶT CẮT BỐ TRÍ THÉP MÓNG {ft.type_code} ({ft.B_mm}x{ft.L_mm})", scx, oy - le - 590.0, height=paper_h("sub_note", sc) * 1.15, layer="KC_TEXT", bold=True)
    add_text(msp, f"TL : 1/{sc}", scx, oy - le - 690.0, height=paper_h("rebar_note", sc), layer="KC_TEXT")
    return sx + L + 950.0


def draw_foundation_detail_sheets(
    doc: Any,
    sheet_manager: A3SheetManager,
    info: ProjectInfo,
    results: ProjectResults,
    fnd_spec: Optional[FoundationPlanSheetSpec] = None,
    start_sheet_no: int = 3,
    max_sheets: int = 6,
) -> List[SheetSlot]:
    """Dựng các tờ A3 Chi tiết từng loại Móng TL 1/25 (mỗi tờ xếp tối đa 2 loại Móng chuẩn m.pdf)."""
    spec = fnd_spec or build_foundation_plan_spec(info, results)
    if not spec.foundation_types:
        return []

    msp = doc.modelspace()
    slots: List[SheetSlot] = []
    sh_no = int(start_sheet_no)

    for i in range(0, len(spec.foundation_types), 2):
        if len(slots) >= max_sheets:
            break
        pair = spec.foundation_types[i : i + 2]
        max_l = max(ft.L_mm for ft in pair)
        sc = 25 if max_l <= 2800 else (35 if max_l <= 4000 else 50)
        codes_lbl = ", ".join(ft.type_code for ft in pair)
        slot = sheet_manager.allocate_sheet(
            sheet_code=f"KC-{sh_no:02d}",
            sheet_title=f"CHI TIẾT MÓNG {codes_lbl}",
            scale=sc,
        )
        sh_no += 1
        slots.append(slot)

        band_h = slot.draw_h / max(1, len(pair))
        for idx_p, ft in enumerate(pair):
            oy_f = slot.draw_y1 - (idx_p + 1) * band_h + 720.0 * (sc / 25.0)
            ox_f = slot.draw_x0 + 680.0 * (sc / 25.0)
            _draw_single_foundation_pair_dxf(doc, msp, ox_f, oy_f, ft, scale=sc)

    return slots


def export_foundations_dxf_bytes(
    info: ProjectInfo,
    results: ProjectResults,
) -> bytes:
    """Xuất trọn bộ tờ bản vẽ Phần Móng (MB Móng – Đà kiềng mbt1.pdf + Chi tiết Móng m.pdf) sang .dxf."""
    doc = create_standard_dxf_doc()
    mgr = A3SheetManager(doc, info=info)
    _, fnd_spec = draw_foundation_plan_sheet(doc, mgr, info, results, sheet_code="KC-02")
    draw_foundation_detail_sheets(doc, mgr, info, results, fnd_spec=fnd_spec, start_sheet_no=3)
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue().encode("utf-8")
