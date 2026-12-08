"""Xuất bản vẽ AutoCAD (.dxf R2010) phân lớp Layer chuẩn cho nhánh Thiết kế MEP (Điện & Cấp thoát nước).

Gồm 4 bản vẽ bố trí cạnh nhau trong Model Space (đơn vị mm):
- Bản vẽ 1 (MEP-01): Sơ đồ nguyên lý cấp điện đơn tuyến (SLD) + Tiếp địa
- Bản vẽ 2 (MEP-02): Mặt bằng Bố trí Chiếu sáng, Công tắc & Ổ cắm (Tầng 1 & Tầng điển hình)
- Bản vẽ 3 (MEP-03): Mặt bằng Cấp nước Lạnh/Nóng & Thoát nước Đen/Xám/Mưa
- Bản vẽ 4 (MEP-04): Sơ đồ Trục đứng Cấp–Thoát nước & Chi tiết Bể tự hoại 3 ngăn (50-25-25%)
"""

from __future__ import annotations

import io
from typing import Any, Optional, Tuple

import ezdxf

from core.mep.mep_plumbing_models import MEPFullDesignResult

MEP_DXF_LAYERS = {
    "MEP_GRID": (8, "CENTER"),
    "MEP_ARCH_WALL": (7, "CONTINUOUS"),
    "MEP_E_SLD": (1, "CONTINUOUS"),
    "MEP_E_LIGHT": (2, "CONTINUOUS"),
    "MEP_E_POWER": (5, "CONTINUOUS"),
    "MEP_E_GROUND": (3, "DASHED"),
    "MEP_W_COLD": (4, "CONTINUOUS"),
    "MEP_W_HOT": (1, "DASHED"),
    "MEP_W_DRAIN_BLK": (6, "CONTINUOUS"),
    "MEP_W_DRAIN_GRY": (3, "CONTINUOUS"),
    "MEP_W_VENT": (9, "DASHED"),
    "MEP_W_STORM": (140, "CONTINUOUS"),
    "MEP_DIM": (8, "CONTINUOUS"),
    "MEP_TEXT": (7, "CONTINUOUS"),
    "MEP_TITLE": (7, "CONTINUOUS"),
}


def _add_rect(msp: Any, x0: float, y0: float, x1: float, y1: float, layer: str) -> None:
    msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)], dxfattribs={"layer": layer})


def _add_text(msp: Any, txt: str, x: float, y: float, height: float = 220.0, layer: str = "MEP_TEXT") -> None:
    msp.add_text(str(txt), dxfattribs={"layer": layer, "height": height, "insert": (x, y)})


def _draw_sheet_frame(msp: Any, ox: float, oy: float, w: float, h: float, code: str, title: str, proj: str) -> None:
    _add_rect(msp, ox, oy, ox + w, oy + h, "MEP_TITLE")
    _add_rect(msp, ox + 250, oy + 250, ox + w - 250, oy + h - 250, "MEP_TITLE")
    # Khung tên góc dưới phải
    tb_w, tb_h = min(9000.0, w * 0.38), 2200.0
    tx0, ty0 = ox + w - 250 - tb_w, oy + 250
    _add_rect(msp, tx0, ty0, tx0 + tb_w, ty0 + tb_h, "MEP_TITLE")
    msp.add_line((tx0, ty0 + 1100), (tx0 + tb_w, ty0 + 1100), dxfattribs={"layer": "MEP_TITLE"})
    _add_text(msp, f"DU AN: {proj}", tx0 + 200, ty0 + 1500, height=260, layer="MEP_TITLE")
    _add_text(msp, f"{code} - {title}", tx0 + 200, ty0 + 480, height=280, layer="MEP_TITLE")
    _add_text(msp, f"BAN VE {code}: {title}", ox + 600, oy + h - 900, height=420, layer="MEP_TITLE")


def _draw_sld_sheet(msp: Any, full_res: MEPFullDesignResult, ox: float, oy: float, proj: str) -> None:
    elec = full_res.electrical
    msb = elec.msb_panel
    panels = list(elec.db_panels) + [msb]
    col_step = 4200.0
    sw = max(24000.0, len(panels) * col_step + 4000.0)
    sh = 20000.0
    _draw_sheet_frame(msp, ox, oy, sw, sh, "MEP-01", "SO DO NGUYEN LY CAP DIEN DON TUYEN (SLD)", proj)

    mid_x = ox + sw * 0.5
    top_y = oy + sh - 2600.0
    # Công tơ EVN -> MSB
    _add_rect(msp, mid_x - 2400, top_y - 900, mid_x + 2400, top_y, "MEP_E_SLD")
    _add_text(msp, f"CONG TO EVN ({elec.phase_mode}) P={elec.total_p_calc_kw:.2f}kW Ib={elec.total_ib_a:.1f}A", mid_x - 2200, top_y - 550, 210, "MEP_TEXT")
    bus_y = top_y - 2600.0
    msp.add_line((mid_x, top_y - 900), (mid_x, bus_y), dxfattribs={"layer": "MEP_E_SLD"})
    _add_text(msp, f"{msb.main_breaker_type} {msb.main_poles}-{msb.main_in_a}A | {msb.feeder_cable_spec}", mid_x + 200, top_y - 1850, 190, "MEP_E_SLD")

    # SPD & Tiếp địa
    msp.add_line((mid_x - 2600, bus_y), (mid_x - 2600, bus_y + 1100), dxfattribs={"layer": "MEP_E_GROUND"})
    _add_text(msp, f"SPD {elec.grounding.spd_imax_ka}kA -> PE {elec.grounding.earth_cable_mm2:g}mm2 ({elec.grounding.num_rods} coc, R={elec.grounding.r_ground_ohm:.2f} Ohm)", mid_x - 6200, bus_y + 1200, 180, "MEP_E_GROUND")

    # Thanh cái MSB
    bx0 = ox + 2400.0
    bx1 = bx0 + max(1, len(panels) - 1) * col_step
    msp.add_line((bx0, bus_y), (bx1, bus_y), dxfattribs={"layer": "MEP_E_SLD"})

    for idx, pnl in enumerate(panels):
        cx = bx0 + idx * col_step
        db_top = bus_y - 1800.0
        msp.add_line((cx, bus_y), (cx, db_top), dxfattribs={"layer": "MEP_E_POWER"})
        _add_rect(msp, cx - 1600, db_top - 900, cx + 1600, db_top, "MEP_E_POWER")
        _add_text(msp, f"{pnl.panel_id} ({pnl.phase_mode}) {pnl.main_in_a}A", cx - 1450, db_top - 520, 200, "MEP_TEXT")
        if not pnl.is_msb:
            _add_text(msp, f"{pnl.feeder_phase_mm2:g}mm2 L={pnl.feeder_length_m:.0f}m", cx + 120, bus_y - 1050, 160, "MEP_E_POWER")

        # Lộ nhánh dọc dưới tủ
        n_c = len(pnl.circuits)
        if n_c > 0:
            y_last = db_top - 1600.0 - (n_c - 1) * 950.0
            msp.add_line((cx - 1500, db_top - 900), (cx - 1500, y_last), dxfattribs={"layer": "MEP_E_POWER"})
        for ci, c in enumerate(pnl.circuits):
            cy = db_top - 1600.0 - ci * 950.0
            lay = "MEP_E_LIGHT" if c.category == "lighting" else "MEP_E_POWER"
            msp.add_line((cx - 1500, cy), (cx - 1000, cy), dxfattribs={"layer": lay})
            rcd_t = f" {c.rcd_ma}mA" if c.rcd_ma else ""
            _add_text(msp, f"{c.circuit_id} [{c.phase}] {c.breaker_type} {c.in_a}A{rcd_t} | {c.cable_phase_mm2:g}mm2 dU={c.total_delta_u_pct:.2f}%", cx - 920, cy - 80, 150, lay)


def _draw_rooms_plan_mm(msp: Any, full_res: MEPFullDesignResult, story_idx: int, px: float, py: float) -> Tuple[float, float]:
    mep_in = full_res.mep_input
    w_mm = mep_in.width_m * 1000.0
    l_mm = mep_in.length_m * 1000.0
    _add_rect(msp, px, py, px + w_mm, py + l_mm, "MEP_ARCH_WALL")
    for gx in mep_in.grid_x_m:
        msp.add_line((px + gx * 1000.0, py - 600), (px + gx * 1000.0, py + l_mm + 600), dxfattribs={"layer": "MEP_GRID"})
    for gy in mep_in.grid_y_m:
        msp.add_line((px - 600, py + gy * 1000.0), (px + w_mm + 600, py + gy * 1000.0), dxfattribs={"layer": "MEP_GRID"})
    for r in mep_in.rooms:
        if r.story_index == story_idx:
            _add_rect(msp, px + r.x0_m * 1000.0, py + r.y0_m * 1000.0, px + r.x1_m * 1000.0, py + r.y1_m * 1000.0, "MEP_ARCH_WALL")
            _add_text(msp, f"{r.room_id} ({r.area_m2:.1f}m2)", px + r.x0_m * 1000.0 + 180, py + r.y1_m * 1000.0 - 420, 180, "MEP_TEXT")
    # Kích thước bao
    _add_text(msp, f"B = {mep_in.width_m:.2f}m", px + w_mm * 0.4, py - 950, 210, "MEP_DIM")
    _add_text(msp, f"L = {mep_in.length_m:.2f}m", px - 2200, py + l_mm * 0.5, 210, "MEP_DIM")
    return w_mm, l_mm


def _draw_elec_plans_sheet(msp: Any, full_res: MEPFullDesignResult, ox: float, oy: float, proj: str) -> None:
    mep_in = full_res.mep_input
    elec = full_res.electrical
    stories = sorted({r.story_index for r in mep_in.rooms if r.story_index >= 0})[:2]
    if not stories:
        stories = [0]
    w_mm = mep_in.width_m * 1000.0
    l_mm = mep_in.length_m * 1000.0
    sw = max(22000.0, len(stories) * (w_mm + 4500.0) + 5000.0)
    sh = max(20000.0, l_mm + 6500.0)
    _draw_sheet_frame(msp, ox, oy, sw, sh, "MEP-02", "MAT BANG CHIEU SANG & O CAM DIEN", proj)

    for idx, s_idx in enumerate(stories):
        px = ox + 3000.0 + idx * (w_mm + 4500.0)
        py = oy + 3200.0
        _draw_rooms_plan_mm(msp, full_res, s_idx, px, py)
        _add_text(msp, f"TANG {s_idx + 1}: CHIEU SANG + O CAM", px, py + l_mm + 900, 260, "MEP_TEXT")

        # Đèn & công tắc
        for rl in elec.lighting_results:
            if rl.story_index != s_idx:
                continue
            prev_pt = None
            for fx in rl.fixtures:
                cx, cy = px + fx.x_m * 1000.0, py + fx.y_m * 1000.0
                msp.add_circle((cx, cy), radius=180.0, dxfattribs={"layer": "MEP_E_LIGHT"})
                msp.add_line((cx - 180, cy), (cx + 180, cy), dxfattribs={"layer": "MEP_E_LIGHT"})
                msp.add_line((cx, cy - 180), (cx, cy + 180), dxfattribs={"layer": "MEP_E_LIGHT"})
                if prev_pt is not None:
                    msp.add_line(prev_pt, (cx, cy), dxfattribs={"layer": "MEP_E_LIGHT"})
                prev_pt = (cx, cy)
            for sw_pt in rl.switches:
                sx, sy = px + sw_pt.x_m * 1000.0, py + sw_pt.y_m * 1000.0
                _add_rect(msp, sx - 120, sy - 120, sx + 120, sy + 120, "MEP_E_LIGHT")
                _add_text(msp, "SW", sx + 150, sy - 60, 130, "MEP_E_LIGHT")

        # Ổ cắm & điều hòa
        pnl = next((p for p in elec.db_panels if p.story_index == s_idx), None)
        if pnl is not None:
            dbx, dby = px + pnl.x_m * 1000.0, py + pnl.y_m * 1000.0
            _add_rect(msp, dbx - 220, dby - 150, dbx + 220, dby + 150, "MEP_E_POWER")
            _add_text(msp, pnl.panel_id, dbx + 260, dby - 80, 170, "MEP_E_POWER")
            for c in pnl.circuits:
                for sk in c.sockets:
                    kx, ky = px + sk.x_m * 1000.0, py + sk.y_m * 1000.0
                    msp.add_circle((kx, ky), radius=140.0, dxfattribs={"layer": "MEP_E_POWER"})
                    msp.add_line((dbx, dby), (kx, ky), dxfattribs={"layer": "MEP_E_POWER"})


def _draw_plumbing_plans_sheet(msp: Any, full_res: MEPFullDesignResult, ox: float, oy: float, proj: str) -> None:
    mep_in = full_res.mep_input
    w_mm = mep_in.width_m * 1000.0
    l_mm = mep_in.length_m * 1000.0
    sw = max(22000.0, 2 * (w_mm + 4500.0) + 5000.0)
    sh = max(20000.0, l_mm + 6500.0)
    _draw_sheet_frame(msp, ox, oy, sw, sh, "MEP-03", "MAT BANG CAP NUOC & THOAT NUOC", proj)

    shafts = [n for n in mep_in.riser_nodes if n.node_type == "WATER_SHAFT"]
    sh_x = (shafts[0].x_m if shafts else mep_in.width_m - 0.30) * 1000.0
    sh_y = (shafts[0].y_m if shafts else mep_in.length_m * 0.50) * 1000.0

    # Khung trái: Cấp nước Tầng 1
    px1, py1 = ox + 3000.0, oy + 3200.0
    _draw_rooms_plan_mm(msp, full_res, 0, px1, py1)
    _add_text(msp, "MAT BANG CAP NUOC LANH/NONG (PPR)", px1, py1 + l_mm + 900, 250, "MEP_W_COLD")
    _add_rect(msp, px1 + sh_x - 200, py1 + sh_y - 200, px1 + sh_x + 200, py1 + sh_y + 200, "MEP_W_COLD")
    for r in mep_in.rooms:
        if r.story_index == 0 and r.fixtures:
            rx = px1 + 0.5 * (r.x0_m + r.x1_m) * 1000.0
            ry = py1 + 0.5 * (r.y0_m + r.y1_m) * 1000.0
            msp.add_line((px1 + sh_x, py1 + sh_y), (rx, ry), dxfattribs={"layer": "MEP_W_COLD"})
            if mep_in.has_solar_water_heater:
                msp.add_line((px1 + sh_x - 150, py1 + sh_y), (rx - 150, ry), dxfattribs={"layer": "MEP_W_HOT"})

    # Khung phải: Thoát nước & Bể tự hoại 3 ngăn
    px2, py2 = px1 + w_mm + 4500.0, oy + 3200.0
    _draw_rooms_plan_mm(msp, full_res, 0, px2, py2)
    _add_text(msp, "MAT BANG THOAT NUOC DEN/XAM/MUA & BE PHOI", px2, py2 + l_mm + 900, 250, "MEP_W_DRAIN_BLK")
    sp = full_res.drainage.septic_tank
    bx0 = px2 + max(300.0, w_mm * 0.5 - sp.width_m * 500.0)
    by0 = py2 + max(500.0, sh_y + 400.0)
    _add_rect(msp, bx0, by0, bx0 + sp.width_m * 1000.0, by0 + sp.length_m * 1000.0, "MEP_W_DRAIN_BLK")
    _add_text(msp, f"BE TU HOAI {sp.volume_useful_m3:.1f}m3", bx0 + 100, by0 + 400, 170, "MEP_W_DRAIN_BLK")
    msp.add_line((px2 + sh_x, py2 + sh_y), (bx0 + sp.width_m * 500.0, by0 + sp.length_m * 500.0), dxfattribs={"layer": "MEP_W_DRAIN_BLK"})
    msp.add_line((bx0 + sp.width_m * 500.0, by0), (bx0 + sp.width_m * 500.0, py2), dxfattribs={"layer": "MEP_W_DRAIN_BLK"})
    msp.add_line((px2 + sh_x - 200, py2 + sh_y), (px2 + sh_x - 200, py2), dxfattribs={"layer": "MEP_W_DRAIN_GRY"})
    # 2 trục nước mưa
    msp.add_circle((px2 + 250, py2 + 250), radius=180, dxfattribs={"layer": "MEP_W_STORM"})
    msp.add_circle((px2 + w_mm - 250, py2 + l_mm - 250), radius=180, dxfattribs={"layer": "MEP_W_STORM"})


def _draw_riser_and_septic_sheet(msp: Any, full_res: MEPFullDesignResult, ox: float, oy: float, proj: str) -> None:
    mep_in = full_res.mep_input
    ws = full_res.water_supply
    dr = full_res.drainage
    sp = dr.septic_tank
    sw, sh = 24000.0, 20000.0
    _draw_sheet_frame(msp, ox, oy, sw, sh, "MEP-04", "TRUC DUNG CAP-THOAT NUOC & CHI TIET BE TU HOAI 3 NGAN", proj)

    # Nửa trái: Trục đứng cấp thoát nước
    rx = ox + 2200.0
    ry = oy + 4500.0
    h_tot_mm = min(11500.0, mep_in.total_height_m * 700.0)
    msp.add_line((rx + 1500, ry), (rx + 1500, ry + h_tot_mm + 1200), dxfattribs={"layer": "MEP_W_COLD"})
    msp.add_line((rx + 2600, ry + 500), (rx + 2600, ry + h_tot_mm + 1000), dxfattribs={"layer": "MEP_W_HOT"})
    msp.add_line((rx + 5200, ry), (rx + 5200, ry + h_tot_mm), dxfattribs={"layer": "MEP_W_DRAIN_BLK"})
    msp.add_line((rx + 6400, ry), (rx + 6400, ry + h_tot_mm), dxfattribs={"layer": "MEP_W_DRAIN_GRY"})
    msp.add_line((rx + 7400, ry), (rx + 7400, ry + h_tot_mm + 1000), dxfattribs={"layer": "MEP_W_VENT"})
    msp.add_line((rx + 8600, ry), (rx + 8600, ry + h_tot_mm), dxfattribs={"layer": "MEP_W_STORM"})

    _add_rect(msp, rx + 600, ry + h_tot_mm + 1200, rx + 3400, ry + h_tot_mm + 2400, "MEP_W_COLD")
    _add_text(msp, f"BON MAI {ws.roof_tank.volume_l}L + NLMT {ws.solar_heater.volume_l}L", rx + 700, ry + h_tot_mm + 1650, 180, "MEP_W_COLD")
    _add_rect(msp, rx + 600, ry - 1500, rx + 3400, ry - 200, "MEP_W_COLD")
    _add_text(msp, f"BE NGAM {ws.underground_tank.volume_m3:.1f}m3", rx + 800, ry - 950, 180, "MEP_W_COLD")

    # Nửa phải: Chi tiết Bể tự hoại 3 ngăn (scale 1:1 -> mm * 2.5 để rõ nét)
    sc = 2500.0
    sx = ox + 13200.0
    sy = oy + 11000.0
    l_mm = sp.length_m * sc
    w_mm = sp.width_m * sc
    h_mm = sp.total_depth_m * sc
    l1, l2, _ = [v * sc for v in sp.chamber_lengths_m]

    # Mặt bằng bể
    _add_rect(msp, sx, sy, sx + l_mm, sy + w_mm, "MEP_W_DRAIN_BLK")
    msp.add_line((sx + l1, sy), (sx + l1, sy + w_mm), dxfattribs={"layer": "MEP_W_DRAIN_BLK"})
    msp.add_line((sx + l1 + l2, sy), (sx + l1 + l2, sy + w_mm), dxfattribs={"layer": "MEP_W_DRAIN_BLK"})
    _add_text(msp, f"MAT BANG BE TU HOAI 3 NGAN ({sp.length_m}x{sp.width_m}m, Vu={sp.volume_useful_m3}m3)", sx, sy + w_mm + 400, 210, "MEP_TEXT")

    # Mặt cắt dọc bể phía dưới
    sy2 = oy + 4500.0
    _add_rect(msp, sx, sy2, sx + l_mm, sy2 + h_mm, "MEP_W_DRAIN_BLK")
    msp.add_line((sx, sy2 + sp.water_depth_m * sc), (sx + l_mm, sy2 + sp.water_depth_m * sc), dxfattribs={"layer": "MEP_W_COLD"})
    msp.add_line((sx + l1, sy2), (sx + l1, sy2 + h_mm - 300), dxfattribs={"layer": "MEP_W_DRAIN_BLK"})
    msp.add_line((sx + l1 + l2, sy2), (sx + l1 + l2, sy2 + h_mm - 300), dxfattribs={"layer": "MEP_W_DRAIN_BLK"})
    msp.add_line((sx + 0.5 * l1, sy2 + h_mm), (sx + 0.5 * l1, sy2 + h_mm + 1200), dxfattribs={"layer": "MEP_W_VENT"})
    _add_text(msp, f"MAT CAT DOC 1-1: H_nuoc={sp.water_depth_m}m, H_tong={sp.total_depth_m}m, Ong thong hoi D{sp.vent_dn_mm}", sx, sy2 - 500, 190, "MEP_DIM")


def export_mep_dxf_bytes(full_res: MEPFullDesignResult, info: Optional[Any] = None) -> bytes:
    """Xuất trọn bộ 4 bản vẽ MEP ra tệp AutoCAD .dxf (UTF-8 bytes)."""
    doc = ezdxf.new("R2010")
    for ltype in ("DASHED", "CENTER"):
        if ltype not in doc.linetypes:
            pattern = [0.6, 0.4, -0.2] if ltype == "DASHED" else [1.2, 0.8, -0.15, 0.1, -0.15]
            doc.linetypes.add(ltype, pattern=pattern)
    for lname, (col, ltype) in MEP_DXF_LAYERS.items():
        if lname not in doc.layers:
            doc.layers.add(lname, color=col, linetype=ltype)

    msp = doc.modelspace()
    proj = str(getattr(info, "project_name", None) or full_res.mep_input.project_name or "DU AN MEP")
    _draw_sld_sheet(msp, full_res, 0.0, 0.0, proj)
    _draw_elec_plans_sheet(msp, full_res, 32000.0, 0.0, proj)
    _draw_plumbing_plans_sheet(msp, full_res, 64000.0, 0.0, proj)
    _draw_riser_and_septic_sheet(msp, full_res, 96000.0, 0.0, proj)

    s_buf = io.StringIO()
    doc.write(s_buf)
    return s_buf.getvalue().encode("utf-8")
