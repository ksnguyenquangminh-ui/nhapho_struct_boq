"""Bộ dựng tờ bản vẽ AutoCAD (.dxf) chuẩn thi công cho Mặt bằng Dầm (mbd.pdf) & Mặt bằng Thép Sàn tách 2 tờ Lớp Dưới (3.pdf) / Lớp Trên (s.pdf)."""

from __future__ import annotations

import io
import logging
from typing import (
    Any,
    Dict,
    List,
    Sequence,
    Tuple,
)

from ezdxf.enums import TextEntityAlignment

from core.cad.plan_detailing_specs import (
    BeamPlanSheetSpec,
    SlabPlanSheetSpec,
    build_beam_plan_spec,
    build_slab_plan_spec,
)
from exporters.cad_standards import (
    A3SheetManager,
    SheetSlot,
    add_dim_chain,
    add_linear_dim,
    add_pattern_rect,
    add_rect,
    add_slab_rebar_with_hooks,
    add_solid_rect,
    add_text,
    format_rebar_callout_tcvn,
    create_standard_dxf_doc,
    insert_axis_bubble,
    paper_h,
    recommend_plan_scale,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults

logger = logging.getLogger(__name__)


def _draw_plan_grid_and_dims(
    doc: Any,
    msp: Any,
    ox: float,
    oy: float,
    disp_w: float,
    disp_h: float,
    h_coords: Sequence[float],
    h_labels: Sequence[str],
    v_coords: Sequence[float],
    v_labels: Sequence[str],
    edge_h_pts: Sequence[float],
    edge_v_pts: Sequence[float],
    sc: int,
) -> None:
    """Vẽ lưới trục + BLK_TRUC 2 đầu + 3 hàng Dim _ARCHTICK chuẩn mbd.pdf / 3.pdf / s.pdf."""
    ext = 20.0 * sc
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

    clean_h = sorted({round(v, 0) for v in edge_h_pts if -2500.0 <= v <= disp_w + 2500.0})
    add_dim_chain(doc, msp, [ox + v for v in clean_h], ref_coord=oy + disp_h, dim_line_coord=oy + disp_h + 6.0 * sc, scale=sc, orientation="H")
    add_dim_chain(doc, msp, [ox + v for v in h_coords], ref_coord=oy + disp_h, dim_line_coord=oy + disp_h + 12.0 * sc, scale=sc, orientation="H")
    add_linear_dim(doc, msp, (ox, oy + disp_h), (ox + disp_w, oy + disp_h), base=(ox + disp_w * 0.5, oy + disp_h + 17.5 * sc), scale=sc, angle=0.0)

    clean_v = sorted({round(v, 0) for v in edge_v_pts if -2500.0 <= v <= disp_h + 2500.0})
    add_dim_chain(doc, msp, [oy + v for v in clean_v], ref_coord=ox + disp_w, dim_line_coord=ox + disp_w + 6.5 * sc, scale=sc, orientation="V")
    add_linear_dim(doc, msp, (ox + disp_w, oy), (ox + disp_w, oy + disp_h), base=(ox + disp_w + 12.5 * sc, oy + disp_h * 0.5), scale=sc, angle=90.0)


# ==============================================================================
# 1. MẶT BẰNG BỐ TRÍ DẦM TỪNG TẦNG (CHUẨN mbd.pdf)
# ==============================================================================
def draw_beam_plan_sheets(
    doc: Any,
    sheet_manager: A3SheetManager,
    info: ProjectInfo,
    start_sheet_no: int = 6,
    max_sheets: int = 8,
) -> List[SheetSlot]:
    """Dựng các tờ A3 Mặt bằng Bố trí Dầm (TL 1/50, 2 nét đúng bề rộng, cột SOLID, lỗ mở gạch chéo X)."""
    info.ensure_story_layouts()
    if not info.stories:
        return []

    msp = doc.modelspace()
    grouped: List[Tuple[List[str], BeamPlanSheetSpec]] = []
    sig_idx: Dict[Any, int] = {}
    for s_idx in range(len(info.stories)):
        spec = build_beam_plan_spec(info, story_index=s_idx)
        sig = (
            tuple((b.label, b.b_mm, b.h_mm, round(b.x0_mm, 0), round(b.y0_mm, 0), round(b.x1_mm, 0), round(b.y1_mm, 0)) for b in spec.beams),
            tuple((o.kind, round(o.x0_mm, 0), round(o.y0_mm, 0), round(o.x1_mm, 0), round(o.y1_mm, 0)) for o in spec.openings),
            tuple((bc.side, bc.cantilever_mm) for bc in spec.balconies),
        )
        if sig in sig_idx:
            grouped[sig_idx[sig]][0].append(spec.slab_level_name)
        else:
            sig_idx[sig] = len(grouped)
            grouped.append(([spec.slab_level_name], spec))

    slots: List[SheetSlot] = []
    sh_no = int(start_sheet_no)

    for lvl_names, spec in grouped[:max_sheets]:
        plan_w = spec.x_coords_mm[-1] if spec.x_coords_mm else 4000.0
        plan_l = spec.y_coords_mm[-1] if spec.y_coords_mm else 12000.0
        rotate_plan = plan_l > plan_w * 1.15
        disp_w = plan_l if rotate_plan else plan_w
        disp_h = plan_w if rotate_plan else plan_l

        sc = recommend_plan_scale(disp_w + 2000.0, disp_h + 2000.0, margin_mm=3600.0)
        lvl_lbl = lvl_names[0] if len(lvl_names) == 1 else f"{lvl_names[0]} – {lvl_names[-1]}"
        slot = sheet_manager.allocate_sheet(
            sheet_code=f"KC-{sh_no:02d}",
            sheet_title=f"MẶT BẰNG BỐ TRÍ DẦM {lvl_lbl.upper()}",
            scale=sc,
        )
        sh_no += 1
        slots.append(slot)

        ox = slot.draw_x0 + 0.5 * (slot.draw_w - disp_w)
        oy = slot.draw_y0 + 0.5 * (slot.draw_h - disp_h) + 8.0 * sc

        def _tx(x_mm: float, y_mm: float) -> Tuple[float, float]:
            if rotate_plan:
                return ox + y_mm, oy + (plan_w - x_mm)
            return ox + x_mm, oy + y_mm

        h_coords = spec.y_coords_mm if rotate_plan else spec.x_coords_mm
        h_labels = spec.y_labels if rotate_plan else spec.x_labels
        v_coords = [plan_w - v for v in spec.x_coords_mm] if rotate_plan else spec.y_coords_mm
        v_labels = spec.x_labels if rotate_plan else spec.y_labels

        edge_h_pts = list(h_coords)
        edge_v_pts = list(v_coords)

        # 1. Ban công 4 phía
        for bc in spec.balconies:
            p0, p1 = _tx(bc.x0_mm, bc.y0_mm), _tx(bc.x1_mm, bc.y1_mm)
            rx0, rx1 = min(p0[0], p1[0]), max(p0[0], p1[0])
            ry0, ry1 = min(p0[1], p1[1]), max(p0[1], p1[1])
            add_rect(msp, rx0, ry0, rx1, ry1, layer="KC_NET_THAY")
            edge_h_pts.extend([rx0 - ox, rx1 - ox])
            edge_v_pts.extend([ry0 - oy, ry1 - oy])

        # 2. Dầm 2 nét đúng bề rộng SSOT + ký hiệu DN/DD/DP/DT (bxh)
        th_bm = paper_h("rebar_note", sc) * 0.9
        for bm in spec.beams:
            p0, p1 = _tx(bm.x0_mm, bm.y0_mm), _tx(bm.x1_mm, bm.y1_mm)
            rx0, rx1 = min(p0[0], p1[0]), max(p0[0], p1[0])
            ry0, ry1 = min(p0[1], p1[1]), max(p0[1], p1[1])
            add_rect(msp, rx0, ry0, rx1, ry1, layer="KC_NET_THAY")
            lbl = f"{bm.label}({bm.b_mm}x{bm.h_mm})"
            if (rx1 - rx0) >= (ry1 - ry0):
                add_text(msp, lbl, 0.5 * (rx0 + rx1), ry1 + 2.4 * sc, height=th_bm, layer="KC_TEXT")
            else:
                add_text(msp, lbl, rx0 - 2.4 * sc, 0.5 * (ry0 + ry1), height=th_bm, layer="KC_TEXT", rotation=90.0)

        # 3. Ô cầu thang / thông tầng / lỗ mở giếng trời gạch chéo X nét đứt
        for op in spec.openings:
            p0, p1 = _tx(op.x0_mm, op.y0_mm), _tx(op.x1_mm, op.y1_mm)
            rx0, rx1 = min(p0[0], p1[0]), max(p0[0], p1[0])
            ry0, ry1 = min(p0[1], p1[1]), max(p0[1], p1[1])
            add_rect(msp, rx0, ry0, rx1, ry1, layer="KC_NET_DUT")
            msp.add_line((rx0, ry0), (rx1, ry1), dxfattribs={"layer": "KC_NET_DUT"})
            msp.add_line((rx0, ry1), (rx1, ry0), dxfattribs={"layer": "KC_NET_DUT"})
            add_text(msp, op.label, 0.5 * (rx0 + rx1), 0.5 * (ry0 + ry1), height=th_bm, layer="KC_TEXT")

        # 4. Cột tô đen KC_COT_SOLID
        for _ax, cx0_m, cy0_m, cx1_m, cy1_m in spec.columns:
            p0, p1 = _tx(cx0_m, cy0_m), _tx(cx1_m, cy1_m)
            rx0, rx1 = min(p0[0], p1[0]), max(p0[0], p1[0])
            ry0, ry1 = min(p0[1], p1[1]), max(p0[1], p1[1])
            add_solid_rect(msp, rx0, ry0, rx1, ry1, layer="KC_COT_SOLID", color=7)
            edge_h_pts.extend([rx0 - ox, rx1 - ox])
            edge_v_pts.extend([ry0 - oy, ry1 - oy])

        _draw_plan_grid_and_dims(doc, msp, ox, oy, disp_w, disp_h, h_coords, h_labels, v_coords, v_labels, edge_h_pts, edge_v_pts, sc)

        add_text(msp, f"MẶT BẰNG BỐ TRÍ DẦM {lvl_lbl.upper()}", ox + disp_w * 0.5, oy - 31.0 * sc, height=paper_h("title", sc), layer="KC_TEXT", bold=True)
        add_text(msp, f"TL : 1/{sc}", ox + disp_w * 0.5, oy - 36.0 * sc, height=paper_h("rebar_note", sc), layer="KC_TEXT")
        add_text(
            msp,
            "- COS ±0.000 KẾT CẤU ĐƯỢC TÍNH TẠI MẶT SÀN BÊ TÔNG NỀN TRỆT",
            slot.draw_x0 + 4.0 * sc,
            slot.draw_y0 + 6.0 * sc,
            height=paper_h("rebar_note", sc) * 0.9,
            layer="KC_TEXT",
            align=TextEntityAlignment.MIDDLE_LEFT,
        )

    return slots


# ==============================================================================
# 2. MẶT BẰNG THÉP SÀN TÁCH RIÊNG 2 TỜ: LỚP DƯỚI (3.pdf) & LỚP TRÊN (s.pdf)
# ==============================================================================
def _draw_slab_hatch_legend_dxf(msp: Any, x0: float, y_top: float, spec: SlabPlanSheetSpec, sc: int) -> None:
    """Vẽ khung chú thích 3 loại Hatch sàn chuẩn mẫu 3.pdf & s.pdf."""
    sw_w = 11.0 * sc
    sw_h = 4.2 * sc
    step = 6.2 * sc
    th = paper_h("rebar_note", sc) * 0.88
    items = [
        (None, f"SÀN BTCT {spec.concrete_grade} DÀY {spec.slab_h_default_mm}"),
        ("AR-SAND", f"SÀN NHẤN WC BTCT {spec.concrete_grade} DÀY {spec.slab_h_default_mm}, -0.050 SO VỚI SÀN TẦNG"),
        ("ANSI31", f"SÀN LẬT BAN CÔNG BTCT {spec.concrete_grade} DÀY {spec.slab_h_default_mm}"),
    ]
    for idx, (pat, desc) in enumerate(items):
        ry = y_top - idx * step
        add_rect(msp, x0, ry - sw_h, x0 + sw_w, ry, layer="KC_NET_THAY")
        if pat is not None:
            add_pattern_rect(msp, x0, ry - sw_h, x0 + sw_w, ry, pattern_name=pat, pattern_scale=sc * 0.4, layer="KC_HATCH")
        add_text(msp, desc, x0 + sw_w + 2.5 * sc, ry - sw_h * 0.5, height=th, layer="KC_TEXT", align=TextEntityAlignment.MIDDLE_LEFT)
    add_text(
        msp,
        "- COS ±0.000 KẾT CẤU ĐƯỢC TÍNH TẠI MẶT SÀN BÊ TÔNG NỀN TRỆT",
        x0,
        y_top - len(items) * step - 2.0 * sc,
        height=th,
        layer="KC_TEXT",
        align=TextEntityAlignment.MIDDLE_LEFT,
    )


def _draw_slab_single_layer_sheet(
    doc: Any,
    sheet_manager: A3SheetManager,
    spec: SlabPlanSheetSpec,
    lvl_lbl: str,
    sheet_code: str,
    layer_kind: str,  # "BOTTOM" hoặc "TOP"
) -> SheetSlot:
    """Vẽ 1 tờ A3 Mặt bằng Thép Sàn riêng biệt cho Lớp Dưới (3.pdf) hoặc Lớp Trên (s.pdf)."""
    is_bottom = str(layer_kind).upper() == "BOTTOM"
    layer_vn = "LỚP DƯỚI" if is_bottom else "LỚP TRÊN"
    msp = doc.modelspace()

    plan_w = spec.x_coords_mm[-1] if spec.x_coords_mm else 4000.0
    plan_l = spec.y_coords_mm[-1] if spec.y_coords_mm else 12000.0
    rotate_plan = plan_l > plan_w * 1.15
    disp_w = plan_l if rotate_plan else plan_w
    disp_h = plan_w if rotate_plan else plan_l

    sc = recommend_plan_scale(disp_w + 2400.0, disp_h + 3200.0, margin_mm=3800.0)
    slot = sheet_manager.allocate_sheet(
        sheet_code=sheet_code,
        sheet_title=f"MẶT BẰNG THÉP SÀN {layer_vn} {lvl_lbl.upper()}",
        scale=sc,
    )

    ox = slot.draw_x0 + 0.5 * (slot.draw_w - disp_w)
    oy = slot.draw_y1 - disp_h - 32.0 * sc

    def _tx(x_mm: float, y_mm: float) -> Tuple[float, float]:
        if rotate_plan:
            return ox + y_mm, oy + (plan_w - x_mm)
        return ox + x_mm, oy + y_mm

    h_coords = spec.y_coords_mm if rotate_plan else spec.x_coords_mm
    h_labels = spec.y_labels if rotate_plan else spec.x_labels
    v_coords = [plan_w - v for v in spec.x_coords_mm] if rotate_plan else spec.y_coords_mm
    v_labels = spec.x_labels if rotate_plan else spec.y_labels
    edge_h_pts = list(h_coords)
    edge_v_pts = list(v_coords)

    # 1. Nền các ô sàn (tô Hatch AR-SAND cho sàn nhấn WC) & Ban công 4 phía (Hatch ANSI31)
    for pnl in spec.panels:
        p0, p1 = _tx(pnl.x0_mm, pnl.y0_mm), _tx(pnl.x1_mm, pnl.y1_mm)
        rx0, rx1 = min(p0[0], p1[0]), max(p0[0], p1[0])
        ry0, ry1 = min(p0[1], p1[1]), max(p0[1], p1[1])
        add_rect(msp, rx0, ry0, rx1, ry1, layer="KC_NET_THAY")
        if pnl.is_wc_recessed:
            add_pattern_rect(msp, rx0, ry0, rx1, ry1, pattern_name="AR-SAND", pattern_scale=sc * 0.45, layer="KC_HATCH")

    for bc in spec.balconies:
        p0, p1 = _tx(bc.x0_mm, bc.y0_mm), _tx(bc.x1_mm, bc.y1_mm)
        rx0, rx1 = min(p0[0], p1[0]), max(p0[0], p1[0])
        ry0, ry1 = min(p0[1], p1[1]), max(p0[1], p1[1])
        add_rect(msp, rx0, ry0, rx1, ry1, layer="KC_NET_THAY")
        add_pattern_rect(msp, rx0, ry0, rx1, ry1, pattern_name="ANSI31", pattern_scale=sc * 0.55, layer="KC_HATCH")
        edge_h_pts.extend([rx0 - ox, rx1 - ox])
        edge_v_pts.extend([ry0 - oy, ry1 - oy])

    # 2. Dầm biên/dầm khung & Cột tô đặc KC_COT_SOLID
    for bm in spec.beams:
        p0, p1 = _tx(bm.x0_mm, bm.y0_mm), _tx(bm.x1_mm, bm.y1_mm)
        add_rect(msp, min(p0[0], p1[0]), min(p0[1], p1[1]), max(p0[0], p1[0]), max(p0[1], p1[1]), layer="KC_NET_THAY")
    for _ax, cx0_m, cy0_m, cx1_m, cy1_m in spec.columns:
        p0, p1 = _tx(cx0_m, cy0_m), _tx(cx1_m, cy1_m)
        rx0, rx1 = min(p0[0], p1[0]), max(p0[0], p1[0])
        ry0, ry1 = min(p0[1], p1[1]), max(p0[1], p1[1])
        add_solid_rect(msp, rx0, ry0, rx1, ry1, layer="KC_COT_SOLID", color=7)
        edge_h_pts.extend([rx0 - ox, rx1 - ox])
        edge_v_pts.extend([ry0 - oy, ry1 - oy])

    # 3. Ô cầu thang, thang máy & lỗ mở giếng trời + gia cường 2Ø12 + thép chờ cầu thang 2 LỚP Ø12a150
    th_s = paper_h("rebar_note", sc) * 0.88
    for op in spec.openings:
        p0, p1 = _tx(op.x0_mm, op.y0_mm), _tx(op.x1_mm, op.y1_mm)
        rx0, rx1 = min(p0[0], p1[0]), max(p0[0], p1[0])
        ry0, ry1 = min(p0[1], p1[1]), max(p0[1], p1[1])
        add_rect(msp, rx0, ry0, rx1, ry1, layer="KC_NET_DUT")
        msp.add_line((rx0, ry0), (rx1, ry1), dxfattribs={"layer": "KC_NET_DUT"})
        msp.add_line((rx0, ry1), (rx1, ry0), dxfattribs={"layer": "KC_NET_DUT"})
        if op.kind == "stairwell":
            # Vẽ cụm thép chờ cầu thang 2 LỚP Ø12a150 (chuẩn 3.pdf & s.pdf)
            for k in range(5):
                yd = ry0 + (k + 1) * (ry1 - ry0) / 6.0
                msp.add_line((rx0 - 380.0, yd), (rx0 + 260.0, yd), dxfattribs={"layer": "KC_THEP_CHU"})
            add_text(msp, "THÉP CHỜ CẦU THANG 2 LỚP Ø12a150", 0.5 * (rx0 + rx1), 0.5 * (ry0 + ry1), height=th_s, layer="KC_TEXT", bold=True)
        elif op.has_edge_rebar_2d12:
            # 2Ø12 gia cường 4 mép lỗ mở giếng trời
            ov_gc = 400.0
            for gx in (rx0 - 70.0, rx1 + 70.0):
                msp.add_line((gx, ry0 - ov_gc), (gx, ry1 + ov_gc), dxfattribs={"layer": "KC_THEP_CHU"})
            for gy in (ry0 - 70.0, ry1 + 70.0):
                msp.add_line((rx0 - ov_gc, gy), (rx1 + ov_gc, gy), dxfattribs={"layer": "KC_THEP_CHU"})
            add_text(msp, f"{op.label} (GC 2Ø12)", 0.5 * (rx0 + rx1), 0.5 * (ry0 + ry1), height=th_s, layer="KC_TEXT", bold=True)

    # 4. Vẽ CỐT THÉP TÁCH BIỆT HOÀN TOÀN GIỮA LỚP DƯỚI VÀ LỚP TRÊN
    hk = 130.0
    if is_bottom:
        for pnl in spec.panels:
            p0, p1 = _tx(pnl.x0_mm, pnl.y0_mm), _tx(pnl.x1_mm, pnl.y1_mm)
            rx0, rx1 = min(p0[0], p1[0]), max(p0[0], p1[0])
            ry0, ry1 = min(p0[1], p1[1]), max(p0[1], p1[1])
            cx, cy = 0.5 * (rx0 + rx1), 0.5 * (ry0 + ry1)

            # Thanh ngang lớp dưới (móc hướng lên trên chuẩn TCVN 6084:2012)
            yh = ry0 + 0.34 * (ry1 - ry0)
            add_slab_rebar_with_hooks(msp, (rx0 + 110.0, yh), (rx1 - 110.0, yh), layer_kind="BOTTOM", hook_len_mm=hk, width_mm=14.0)
            # Thanh đứng lớp dưới (móc hướng sang phải chuẩn TCVN 6084:2012)
            xv = rx0 + 0.34 * (rx1 - rx0)
            add_slab_rebar_with_hooks(msp, (xv, ry0 + 110.0), (xv, ry1 - 110.0), layer_kind="BOTTOM", hook_len_mm=hk, width_mm=14.0)

            h_lbl = format_rebar_callout_tcvn(pnl.bot_y_label if rotate_plan else pnl.bot_x_label)
            v_lbl = format_rebar_callout_tcvn(pnl.bot_x_label if rotate_plan else pnl.bot_y_label)
            add_text(msp, h_lbl, cx, yh - 2.6 * sc, height=th_s, layer="KC_TEXT")
            add_text(msp, v_lbl, xv - 2.6 * sc, cy, height=th_s, layer="KC_TEXT", rotation=90.0)

            # Nhãn SÀN D100 / D120 đóng khung chữ nhật gọn (chuẩn 3.pdf)
            tag_s = f"SÀN D{pnl.h_mm}"
            add_rect(msp, cx - 5.5 * sc, cy + 1.5 * sc, cx + 5.5 * sc, cy + 5.5 * sc, layer="KC_NET_THAY")
            add_text(msp, tag_s, cx, cy + 3.5 * sc, height=th_s, layer="KC_TEXT", bold=True)

            # Nếu ô sàn nhấn WC -> bổ sung thép gia cố tường vệ sinh 3Ø10a50 (chuẩn 3.pdf)
            if pnl.is_wc_recessed:
                for off_w in (-50.0, 0.0, 50.0):
                    msp.add_line((rx0 - 250.0, ry1 + off_w), (rx1 + 250.0, ry1 + off_w), dxfattribs={"layer": "KC_THEP_CHU"})
                add_text(msp, "THÉP GIA CỐ TƯỜNG VỆ SINH 3Ø10a50", cx, ry1 + 3.2 * sc, height=th_s * 0.85, layer="KC_TEXT")
    else:
        # LỚP TRÊN: Mũ gối L/4 bẻ móc hướng xuống / sang trái kèm con số chiều dài vươn (chuẩn s.pdf)
        for cap in spec.top_caps:
            p0, p1 = _tx(cap.x_start_mm, cap.y_start_mm), _tx(cap.x_end_mm, cap.y_end_mm)
            rx0, rx1 = min(p0[0], p1[0]), max(p0[0], p1[0])
            ry0, ry1 = min(p0[1], p1[1]), max(p0[1], p1[1])
            is_h_disp = (rx1 - rx0) >= (ry1 - ry0)
            ov_txt = f"{cap.overhang_left_mm + cap.overhang_right_mm}" if cap.is_continuous else f"{max(cap.overhang_left_mm, cap.overhang_right_mm)}"

            cap_lbl = format_rebar_callout_tcvn(cap.rebar_label)
            if is_h_disp:
                ym = 0.5 * (ry0 + ry1)
                add_slab_rebar_with_hooks(msp, (rx0, ym), (rx1, ym), layer_kind="TOP", hook_len_mm=hk, width_mm=14.0)
                add_text(msp, ov_txt, 0.5 * (rx0 + rx1), ym + 2.4 * sc, height=th_s * 0.9, layer="KC_DIM", bold=True)
                add_text(msp, cap_lbl, 0.5 * (rx0 + rx1), ym - 3.0 * sc, height=th_s, layer="KC_TEXT")
            else:
                xm = 0.5 * (rx0 + rx1)
                add_slab_rebar_with_hooks(msp, (xm, ry0), (xm, ry1), layer_kind="TOP", hook_len_mm=hk, width_mm=14.0)
                add_text(msp, ov_txt, xm + 2.4 * sc, 0.5 * (ry0 + ry1), height=th_s * 0.9, layer="KC_DIM", bold=True, rotation=90.0)
                add_text(msp, cap_lbl, xm - 3.0 * sc, 0.5 * (ry0 + ry1), height=th_s, layer="KC_TEXT", rotation=90.0)

        # Mũ thép lớp trên Ban công 4 phía (neo vào trong sàn 1.5*L_bc + bẻ móc lớp trên chuẩn TCVN 6084:2012)
        for bc in spec.balconies:
            anc = max(1000.0, 1.5 * float(bc.cantilever_mm))
            if bc.side == "front":
                ba, bb = _tx(0.5 * (bc.x0_mm + bc.x1_mm), bc.y0_mm + 60.0), _tx(0.5 * (bc.x0_mm + bc.x1_mm), anc)
            elif bc.side == "rear":
                ba, bb = _tx(0.5 * (bc.x0_mm + bc.x1_mm), bc.y1_mm - 60.0), _tx(0.5 * (bc.x0_mm + bc.x1_mm), bc.y0_mm - anc)
            elif bc.side == "left":
                ba, bb = _tx(bc.x0_mm + 60.0, 0.5 * (bc.y0_mm + bc.y1_mm)), _tx(anc, 0.5 * (bc.y0_mm + bc.y1_mm))
            else:
                ba, bb = _tx(bc.x1_mm - 60.0, 0.5 * (bc.y0_mm + bc.y1_mm)), _tx(bc.x0_mm - anc, 0.5 * (bc.y0_mm + bc.y1_mm))
            add_slab_rebar_with_hooks(msp, ba, bb, layer_kind="TOP", hook_len_mm=hk, width_mm=15.0)
            bc_lbl = format_rebar_callout_tcvn(bc.top_rebar_label)
            add_text(msp, f"{bc.label}: {bc_lbl}", 0.5 * (ba[0] + bb[0]), 0.5 * (ba[1] + bb[1]) + 2.6 * sc, height=th_s, layer="KC_TEXT", bold=True)

    # 5. Lưới trục, 3 hàng Dim, Khung chú thích Hatch & Tiêu đề
    _draw_plan_grid_and_dims(doc, msp, ox, oy, disp_w, disp_h, h_coords, h_labels, v_coords, v_labels, edge_h_pts, edge_v_pts, sc)
    _draw_slab_hatch_legend_dxf(msp, slot.draw_x0 + 4.0 * sc, slot.draw_y0 + 28.0 * sc, spec, sc)

    add_text(msp, f"MẶT BẰNG BỐ TRÍ THÉP SÀN {layer_vn} {lvl_lbl.upper()}", ox + disp_w * 0.5, oy - 31.0 * sc, height=paper_h("title", sc), layer="KC_TEXT", bold=True)
    add_text(msp, f"TL : 1/{sc}", ox + disp_w * 0.5, oy - 36.0 * sc, height=paper_h("rebar_note", sc), layer="KC_TEXT")
    return slot


def draw_slab_rebar_plan_sheets(
    doc: Any,
    sheet_manager: A3SheetManager,
    info: ProjectInfo,
    results: ProjectResults,
    start_sheet_no: int = 12,
    max_story_groups: int = 5,
) -> List[SheetSlot]:
    """Dựng các cặp tờ A3 Mặt bằng Thép Sàn tách tuyệt đối 2 tờ riêng: Lớp Dưới (3.pdf) & Lớp Trên (s.pdf)."""
    info.ensure_story_layouts()
    if not info.stories:
        return []

    grouped: List[Tuple[List[str], SlabPlanSheetSpec]] = []
    sig_idx: Dict[Any, int] = {}
    for s_idx in range(len(info.stories)):
        spec = build_slab_plan_spec(info, results.slab_results or [], story_index=s_idx)
        sig = (
            tuple((p.panel_id, p.h_mm, p.bot_x_label, p.bot_y_label, p.top_x_label, p.top_y_label, p.is_wc_recessed) for p in spec.panels),
            tuple((o.kind, round(o.x0_mm, 0), round(o.y0_mm, 0), round(o.x1_mm, 0), round(o.y1_mm, 0)) for o in spec.openings),
            tuple((bc.side, bc.cantilever_mm, bc.top_rebar_label) for bc in spec.balconies),
        )
        if sig in sig_idx:
            grouped[sig_idx[sig]][0].append(spec.slab_level_name)
        else:
            sig_idx[sig] = len(grouped)
            grouped.append(([spec.slab_level_name], spec))

    slots: List[SheetSlot] = []
    sh_no = int(start_sheet_no)
    for lvl_names, spec in grouped[:max_story_groups]:
        lvl_lbl = lvl_names[0] if len(lvl_names) == 1 else f"{lvl_names[0]} – {lvl_names[-1]}"
        # Tờ 1: Lớp Dưới (3.pdf)
        slots.append(_draw_slab_single_layer_sheet(doc, sheet_manager, spec, lvl_lbl, f"KC-{sh_no:02d}", "BOTTOM"))
        sh_no += 1
        # Tờ 2: Lớp Trên (s.pdf)
        slots.append(_draw_slab_single_layer_sheet(doc, sheet_manager, spec, lvl_lbl, f"KC-{sh_no:02d}", "TOP"))
        sh_no += 1
    return slots


def export_beam_slab_plans_dxf_bytes(
    info: ProjectInfo,
    results: ProjectResults,
) -> bytes:
    """Xuất bộ tờ Mặt bằng Bố trí Dầm (mbd.pdf) + Mặt bằng Thép Sàn tách 2 tờ Lớp Dưới/Trên (3.pdf & s.pdf)."""
    doc = create_standard_dxf_doc()
    mgr = A3SheetManager(doc, info=info)
    beam_slots = draw_beam_plan_sheets(doc, mgr, info, start_sheet_no=6)
    next_no = 6 + len(beam_slots)
    draw_slab_rebar_plan_sheets(doc, mgr, info, results, start_sheet_no=next_no)
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue().encode("utf-8")
