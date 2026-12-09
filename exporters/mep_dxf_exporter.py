"""Xuất trọn bộ 5 Bản vẽ AutoCAD (.dxf R2010) chuẩn Hồ sơ Thiết kế Điện – Nước Việt Nam.

Chuẩn hóa kỹ thuật CAD VN:
- Hệ thống Layer + Linetype (CENTER, DASHED, CONTINUOUS) + Lineweight in ấn CTB chuẩn.
- Thư viện 15 Block ký hiệu chuyên ngành IEC/TCVN (Đèn LED, Công tắc 1/2 chiều, Ổ cắm thường/IP44,
  Điều hòa, Tủ DB, MCB, RCBO 30mA, Tiếp địa, Van khóa, Van 1 chiều, WC, Phễu sàn FD, Trục mưa).
- Khung tên kỹ thuật chuẩn Việt Nam (TCVN) + Bảng Ký hiệu Quy ước (LEGEND) trên từng bản vẽ mặt bằng.
- 5 bản vẽ bố trí cạnh nhau trong Model Space (đơn vị mm):
  + MEP-01: Sơ đồ nguyên lý cấp điện đơn tuyến (SLD) + Thanh cái L1/L2/L3 + SPD & Tiếp địa + Bảng tổng hợp phụ tải
  + MEP-02: Mặt bằng Chiếu sáng, Công tắc & Ổ cắm – Điều hòa (định tuyến CAD chuẩn + Legend Điện)
  + MEP-03: Mặt bằng Cấp nước Lạnh/Nóng (PPR) & Thoát nước Đen/Xám/Mưa + Bể tự hoại (ống vuông góc + Legend Nước)
  + MEP-04: Sơ đồ Trục đứng Cấp–Thoát nước toàn nhà & Chi tiết Mặt bằng / Mặt cắt Bể tự hoại 3 ngăn (50-25-25%)
  + MEP-05: Chi tiết Đấu nối Đặc biệt (Công tắc đảo chiều/trung gian cầu thang + Bồn mái–Bơm–2 Phao 12V–NLMT + RCBO 30mA)
"""

from __future__ import annotations

import io
from typing import Any, List, Optional, Tuple

import ezdxf

from core.mep.mep_plumbing_models import MEPFullDesignResult

# Giữ trọn vẹn 15 lớp chuẩn cũ (tương thích kiểm thử) + mở rộng lớp khung/ký hiệu/chi tiết đấu nối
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
    "MEP_SYMBOL": (2, "CONTINUOUS"),
    "MEP_WIRE_SPEC": (30, "CONTINUOUS"),
    "MEP_LEGEND": (7, "CONTINUOUS"),
}

_LAYER_LINEWEIGHT = {
    "MEP_GRID": 13,
    "MEP_ARCH_WALL": 35,
    "MEP_E_SLD": 30,
    "MEP_E_LIGHT": 25,
    "MEP_E_POWER": 25,
    "MEP_E_GROUND": 25,
    "MEP_W_COLD": 30,
    "MEP_W_HOT": 25,
    "MEP_W_DRAIN_BLK": 35,
    "MEP_W_DRAIN_GRY": 25,
    "MEP_W_VENT": 18,
    "MEP_W_STORM": 30,
    "MEP_DIM": 15,
    "MEP_TEXT": 18,
    "MEP_TITLE": 30,
    "MEP_SYMBOL": 25,
    "MEP_WIRE_SPEC": 25,
    "MEP_LEGEND": 18,
}


def _ascii_cad(s: str) -> str:
    """Chuyển chuỗi tiếng Việt sang không dấu sạch cho AutoCAD SHX/TXT không lỗi font."""
    trans = str.maketrans(
        "áàảãạăắằẳẵặâấầẩẫậéèẻẽẹêếềểễệíìỉĩịóòỏõọôốồổỗộơớờởỡợúùủũụưứừửữựýỳỷỹỵđ"
        "ÁÀẢÃẠĂẮẰẲẴẶÂẤẦẨẪẬÉÈẺẼẸÊẾỀỂỄỆÍÌỈĨỊÓÒỎÕỌÔỐỒỔỖỘƠỚỜỞỠỢÚÙỦŨỤƯỨỪỬỮỰÝỲỶỸỴĐ–—•°Ω²³",
        "aaaaaaaaaaaaaaaaaeeeeeeeeeeeiiiiiooooooooooooooooouuuuuuuuuuuyyyyyd"
        "AAAAAAAAAAAAAAAAAEEEEEEEEEEEIIIIIOOOOOOOOOOOOOOOOOUUUUUUUUUUUYYYYYD--* O23",
    )
    return str(s).translate(trans)


def _add_rect(msp: Any, x0: float, y0: float, x1: float, y1: float, layer: str) -> None:
    msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)], dxfattribs={"layer": layer})


def _add_text(msp: Any, txt: str, x: float, y: float, height: float = 200.0, layer: str = "MEP_TEXT") -> None:
    msp.add_text(_ascii_cad(txt), dxfattribs={"layer": layer, "height": height, "insert": (x, y)})


def _register_mep_blocks(doc: Any) -> None:
    """Đăng ký 15 Block ký hiệu Điện–Nước chuẩn IEC/TCVN Việt Nam vào tệp DXF."""
    blks = doc.blocks

    # 1. Đèn LED âm trần (vòng tròn + chữ thập)
    if "SYM_LIGHT_LED" not in blks:
        b = blks.new("SYM_LIGHT_LED")
        b.add_circle((0, 0), 170, dxfattribs={"layer": "MEP_E_LIGHT"})
        b.add_line((-170, 0), (170, 0), dxfattribs={"layer": "MEP_E_LIGHT"})
        b.add_line((0, -170), (0, 170), dxfattribs={"layer": "MEP_E_LIGHT"})

    # 2. Công tắc 1 chiều
    if "SYM_SW_1WAY" not in blks:
        b = blks.new("SYM_SW_1WAY")
        b.add_circle((0, 0), 95, dxfattribs={"layer": "MEP_E_LIGHT"})
        b.add_line((65, 65), (210, 210), dxfattribs={"layer": "MEP_E_LIGHT"})
        b.add_line((210, 210), (280, 140), dxfattribs={"layer": "MEP_E_LIGHT"})

    # 3. Công tắc đảo chiều (2 chiều cầu thang)
    if "SYM_SW_2WAY" not in blks:
        b = blks.new("SYM_SW_2WAY")
        b.add_circle((0, 0), 95, dxfattribs={"layer": "MEP_E_LIGHT"})
        b.add_line((65, 65), (210, 210), dxfattribs={"layer": "MEP_E_LIGHT"})
        b.add_line((210, 210), (280, 140), dxfattribs={"layer": "MEP_E_LIGHT"})
        b.add_line((-65, -65), (-210, -210), dxfattribs={"layer": "MEP_E_LIGHT"})

    # 4. Ổ cắm đôi thường (bán nguyệt + 2 chân)
    if "SYM_SOCKET" not in blks:
        b = blks.new("SYM_SOCKET")
        b.add_arc((0, 0), 140, 0, 180, dxfattribs={"layer": "MEP_E_POWER"})
        b.add_line((-140, 0), (140, 0), dxfattribs={"layer": "MEP_E_POWER"})
        b.add_line((-55, 140), (-55, 240), dxfattribs={"layer": "MEP_E_POWER"})
        b.add_line((55, 140), (55, 240), dxfattribs={"layer": "MEP_E_POWER"})

    # 5. Ổ cắm chống nước IP44 / RCBO
    if "SYM_SOCKET_WP" not in blks:
        b = blks.new("SYM_SOCKET_WP")
        b.add_arc((0, 0), 140, 0, 180, dxfattribs={"layer": "MEP_E_SLD"})
        b.add_line((-140, 0), (140, 0), dxfattribs={"layer": "MEP_E_SLD"})
        b.add_line((-140, -50), (140, -50), dxfattribs={"layer": "MEP_E_SLD"})
        b.add_text("WP", dxfattribs={"layer": "MEP_E_SLD", "height": 110, "insert": (160, -40)})

    # 6. Cấp nguồn Điều hòa (AC)
    if "SYM_AC" not in blks:
        b = blks.new("SYM_AC")
        b.add_lwpolyline([(-180, -110), (180, -110), (180, 110), (-180, 110), (-180, -110)], dxfattribs={"layer": "MEP_E_POWER"})
        b.add_text("AC", dxfattribs={"layer": "MEP_E_POWER", "height": 130, "insert": (-110, -60)})

    # 7. Tủ điện DB / MSB (hình chữ nhật chia chéo chuẩn IEC)
    if "SYM_DB" not in blks:
        b = blks.new("SYM_DB")
        b.add_lwpolyline([(-240, -140), (240, -140), (240, 140), (-240, 140), (-240, -140)], dxfattribs={"layer": "MEP_E_SLD"})
        b.add_line((-240, -140), (240, 140), dxfattribs={"layer": "MEP_E_SLD"})

    # 8. Ký hiệu MCB chuẩn IEC (cầu dao 1 cực)
    if "SYM_MCB" not in blks:
        b = blks.new("SYM_MCB")
        b.add_line((-250, 0), (-80, 0), dxfattribs={"layer": "MEP_E_SLD"})
        b.add_line((-80, 0), (110, 130), dxfattribs={"layer": "MEP_E_SLD"})
        b.add_line((110, 0), (260, 0), dxfattribs={"layer": "MEP_E_SLD"})
        b.add_circle((-80, 0), 28, dxfattribs={"layer": "MEP_E_SLD"})

    # 9. Ký hiệu RCBO 30mA (MCB + vòng xuyến dòng rò)
    if "SYM_RCBO" not in blks:
        b = blks.new("SYM_RCBO")
        b.add_line((-250, 0), (-80, 0), dxfattribs={"layer": "MEP_E_SLD"})
        b.add_line((-80, 0), (110, 130), dxfattribs={"layer": "MEP_E_SLD"})
        b.add_line((110, 0), (260, 0), dxfattribs={"layer": "MEP_E_SLD"})
        b.add_circle((175, 0), 75, dxfattribs={"layer": "MEP_E_SLD"})

    # 10. Ký hiệu Tiếp địa 3 vạch ngang chuẩn IEC
    if "SYM_GROUND" not in blks:
        b = blks.new("SYM_GROUND")
        b.add_line((0, 260), (0, 0), dxfattribs={"layer": "MEP_E_GROUND"})
        b.add_line((-220, 0), (220, 0), dxfattribs={"layer": "MEP_E_GROUND"})
        b.add_line((-140, -90), (140, -90), dxfattribs={"layer": "MEP_E_GROUND"})
        b.add_line((-65, -180), (65, -180), dxfattribs={"layer": "MEP_E_GROUND"})

    # 11. Van khóa nước (nơ bướm 2 tam giác đối đỉnh)
    if "SYM_VALVE" not in blks:
        b = blks.new("SYM_VALVE")
        b.add_lwpolyline([(-150, -95), (-150, 95), (150, -95), (150, 95), (-150, -95)], dxfattribs={"layer": "MEP_W_COLD"})

    # 12. Van 1 chiều lá lật
    if "SYM_CHECK_VALVE" not in blks:
        b = blks.new("SYM_CHECK_VALVE")
        b.add_lwpolyline([(-140, -90), (-140, 90), (140, 0), (-140, -90)], dxfattribs={"layer": "MEP_W_COLD"})
        b.add_line((140, -95), (140, 95), dxfattribs={"layer": "MEP_W_COLD"})

    # 13. Bồn cầu (WC)
    if "SYM_WC" not in blks:
        b = blks.new("SYM_WC")
        b.add_lwpolyline([(-180, -240), (180, -240), (180, -90), (-180, -90), (-180, -240)], dxfattribs={"layer": "MEP_W_DRAIN_BLK"})
        b.add_circle((0, 75), 165, dxfattribs={"layer": "MEP_W_DRAIN_BLK"})

    # 14. Phễu thu sàn (FD)
    if "SYM_FD" not in blks:
        b = blks.new("SYM_FD")
        b.add_lwpolyline([(-110, -110), (110, -110), (110, 110), (-110, 110), (-110, -110)], dxfattribs={"layer": "MEP_W_DRAIN_GRY"})
        b.add_circle((0, 0), 75, dxfattribs={"layer": "MEP_W_DRAIN_GRY"})

    # 15. Trục thoát nước mưa
    if "SYM_STORM" not in blks:
        b = blks.new("SYM_STORM")
        b.add_circle((0, 0), 170, dxfattribs={"layer": "MEP_W_STORM"})
        b.add_lwpolyline([(-110, 80), (110, 80), (0, -120), (-110, 80)], dxfattribs={"layer": "MEP_W_STORM"})

    # 16. Công tắc trung gian 4 cực (TCVN)
    if "SYM_SW_3WAY" not in blks:
        b = blks.new("SYM_SW_3WAY")
        b.add_circle((0, 0), 95, dxfattribs={"layer": "MEP_E_LIGHT"})
        for dx, dy in ((200, 200), (-200, 200), (200, -200), (-200, -200)):
            b.add_line((0, 0), (dx, dy), dxfattribs={"layer": "MEP_E_LIGHT"})

    # 17. Đèn tuýp LED 18W (TCVN)
    if "SYM_LIGHT_TUBE" not in blks:
        b = blks.new("SYM_LIGHT_TUBE")
        b.add_lwpolyline([(-320, -70), (320, -70), (320, 70), (-320, 70), (-320, -70)], dxfattribs={"layer": "MEP_E_LIGHT"})
        b.add_line((-320, -130), (-320, 130), dxfattribs={"layer": "MEP_E_LIGHT"})
        b.add_line((320, -130), (320, 130), dxfattribs={"layer": "MEP_E_LIGHT"})


def _draw_sheet_frame(
    msp: Any,
    ox: float,
    oy: float,
    w: float,
    h: float,
    code: str,
    title: str,
    proj: str,
    scale_txt: str = "1/100",
) -> None:
    """Vẽ khung bản vẽ & Khung tên kỹ thuật chuẩn Việt Nam (TCVN)."""
    _add_rect(msp, ox, oy, ox + w, oy + h, "MEP_TITLE")
    _add_rect(msp, ox + 280, oy + 280, ox + w - 280, oy + h - 280, "MEP_TITLE")
    # Dải tiêu đề trên đỉnh
    msp.add_line((ox + 280, oy + h - 1250), (ox + w - 280, oy + h - 1250), dxfattribs={"layer": "MEP_TITLE"})
    _add_text(msp, f"BAN VE {code}: {title}", ox + 600, oy + h - 940, height=400, layer="MEP_TITLE")
    _add_text(msp, f"TY LE: {scale_txt}", ox + w - 3400, oy + h - 900, height=250, layer="MEP_DIM")

    # Khung tên kỹ thuật TCVN góc dưới phải
    tb_w, tb_h = min(10500.0, w * 0.42), 2700.0
    tx0, ty0 = ox + w - 280 - tb_w, oy + 280
    _add_rect(msp, tx0, ty0, tx0 + tb_w, ty0 + tb_h, "MEP_TITLE")
    msp.add_line((tx0, ty0 + 1850), (tx0 + tb_w, ty0 + 1850), dxfattribs={"layer": "MEP_TITLE"})
    msp.add_line((tx0, ty0 + 950), (tx0 + tb_w, ty0 + 950), dxfattribs={"layer": "MEP_TITLE"})
    msp.add_line((tx0 + tb_w * 0.68, ty0), (tx0 + tb_w * 0.68, ty0 + 1850), dxfattribs={"layer": "MEP_TITLE"})

    _add_text(msp, f"DU AN: {proj}", tx0 + 220, ty0 + 2150, height=260, layer="MEP_TITLE")
    _add_text(msp, "HANG MUC: THIET KE HE THONG CO DIEN (MEP)", tx0 + 220, ty0 + 1320, height=210, layer="MEP_TEXT")
    _add_text(msp, f"TEN BV: {title}", tx0 + 220, ty0 + 420, height=230, layer="MEP_TITLE")
    _add_text(msp, f"TY LE: {scale_txt}", tx0 + tb_w * 0.68 + 200, ty0 + 1320, height=210, layer="MEP_TEXT")
    _add_text(msp, f"KY HIEU: {code}", tx0 + tb_w * 0.68 + 200, ty0 + 420, height=290, layer="MEP_E_SLD")


def _draw_legend_box(msp: Any, x0: float, y0: float, title: str, entries: List[Tuple[str, str]]) -> None:
    """Vẽ bảng Ký hiệu Quy ước (LEGEND) chuẩn hồ sơ CAD Việt Nam."""
    bw = 6200.0
    row_h = 650.0
    bh = 900.0 + len(entries) * row_h
    _add_rect(msp, x0, y0, x0 + bw, y0 + bh, "MEP_LEGEND")
    msp.add_line((x0, y0 + bh - 750), (x0 + bw, y0 + bh - 750), dxfattribs={"layer": "MEP_LEGEND"})
    _add_text(msp, title, x0 + 260, y0 + bh - 520, height=230, layer="MEP_TITLE")
    for idx, (blk_name, desc) in enumerate(entries):
        ry = y0 + bh - 1150 - idx * row_h
        if blk_name:
            msp.add_blockref(blk_name, (x0 + 520, ry + 80), dxfattribs={"layer": "MEP_SYMBOL", "xscale": 0.9, "yscale": 0.9})
        _add_text(msp, desc, x0 + 1150, ry, height=175, layer="MEP_TEXT")


def _draw_sld_sheet(msp: Any, full_res: MEPFullDesignResult, ox: float, oy: float, proj: str) -> None:
    elec = full_res.electrical
    msb = elec.msb_panel
    panels = list(elec.db_panels) + [msb]
    col_step = 4800.0
    sw = max(28000.0, len(panels) * col_step + 5500.0)
    sh = 21000.0
    _draw_sheet_frame(msp, ox, oy, sw, sh, "MEP-01", "SO DO NGUYEN LY CAP DIEN DON TUYEN (SLD)", proj, "KTL")

    mid_x = ox + sw * 0.5
    top_y = oy + sh - 2300.0

    # Công tơ EVN -> MCCB tổng MSB
    _add_rect(msp, mid_x - 3200, top_y - 1050, mid_x + 3200, top_y, "MEP_E_SLD")
    _add_text(msp, f"CONG TO EVN ({elec.phase_mode}) - P_dat={elec.total_p_installed_kw:.2f}kW | P_tt={elec.total_p_calc_kw:.2f}kW | Ib={elec.total_ib_a:.1f}A", mid_x - 3000, top_y - 620, 200, "MEP_TEXT")
    bus_y = top_y - 3100.0
    msp.add_line((mid_x, top_y - 1050), (mid_x, bus_y), dxfattribs={"layer": "MEP_E_SLD"})
    msp.add_blockref("SYM_MCB", (mid_x, top_y - 1950), dxfattribs={"layer": "MEP_E_SLD", "rotation": -90, "xscale": 1.4, "yscale": 1.4})
    _add_text(msp, f"{msb.main_breaker_type} {msb.main_poles}-{msb.main_in_a}A (RCD {msb.main_rcd_ma}mA)", mid_x + 350, top_y - 1850, 200, "MEP_E_SLD")
    _add_text(msp, f"CAP TONG: {msb.feeder_cable_spec} | PVC D{msb.feeder_conduit_mm}", mid_x + 350, top_y - 2220, 175, "MEP_TEXT")

    # SPD & Ký hiệu tiếp địa 3 vạch chuẩn IEC
    spd_x = mid_x - 4200.0
    msp.add_line((spd_x, bus_y), (spd_x, bus_y + 1350), dxfattribs={"layer": "MEP_E_GROUND"})
    _add_rect(msp, spd_x - 1600, bus_y + 1350, spd_x + 1600, bus_y + 2250, "MEP_E_GROUND")
    _add_text(msp, f"SPD TYPE 2 ({elec.grounding.spd_imax_ka}kA)", spd_x - 1400, bus_y + 1850, 185, "MEP_E_GROUND")
    _add_text(msp, f"PE {elec.grounding.earth_cable_mm2:g}mm2 | R={elec.grounding.r_ground_ohm:.2f} Ohm", spd_x - 1400, bus_y + 1500, 160, "MEP_E_GROUND")
    msp.add_line((spd_x - 1600, bus_y + 1750), (spd_x - 2400, bus_y + 1750), dxfattribs={"layer": "MEP_E_GROUND"})
    msp.add_blockref("SYM_GROUND", (spd_x - 2400, bus_y + 1480), dxfattribs={"layer": "MEP_E_GROUND", "xscale": 1.3, "yscale": 1.3})

    # Thanh cái đồng MSB (2 nét song song)
    bx0 = ox + 2600.0
    bx1 = bx0 + max(1, len(panels) - 1) * col_step
    msp.add_line((bx0, bus_y + 60), (bx1, bus_y + 60), dxfattribs={"layer": "MEP_E_SLD"})
    msp.add_line((bx0, bus_y - 60), (bx1, bus_y - 60), dxfattribs={"layer": "MEP_E_SLD"})
    _add_text(msp, f"THANH CAI TONG MSB ({elec.phase_mode}) - LECH PHA: {elec.phase_imbalance_pct:.1f}%", bx0, bus_y + 180, 195, "MEP_E_SLD")

    for idx, pnl in enumerate(panels):
        cx = bx0 + idx * col_step
        db_top = bus_y - 2100.0
        msp.add_line((cx, bus_y - 60), (cx, db_top), dxfattribs={"layer": "MEP_E_POWER"})
        msp.add_blockref("SYM_MCB", (cx, bus_y - 1050), dxfattribs={"layer": "MEP_E_POWER", "rotation": -90, "xscale": 1.0, "yscale": 1.0})
        _add_rect(msp, cx - 1950, db_top - 950, cx + 1950, db_top, "MEP_E_POWER")
        _add_text(msp, f"{pnl.panel_id} ({pnl.phase_mode}) {pnl.main_in_a}A | P={pnl.p_calc_kw:.1f}kW", cx - 1800, db_top - 580, 190, "MEP_TEXT")
        if not pnl.is_msb:
            _add_text(msp, f"Cu {pnl.feeder_phase_mm2:g}mm2 / D{pnl.feeder_conduit_mm} (L={pnl.feeder_length_m:.0f}m)", cx + 220, bus_y - 1150, 155, "MEP_E_POWER")

        n_c = len(pnl.circuits)
        bus_local = cx - 1800.0
        if n_c > 0:
            y_last = db_top - 1650.0 - (n_c - 1) * 980.0
            msp.add_line((bus_local, db_top - 950), (bus_local, y_last), dxfattribs={"layer": "MEP_E_POWER"})
        for ci, c in enumerate(pnl.circuits):
            cy = db_top - 1650.0 - ci * 980.0
            lay = "MEP_E_LIGHT" if c.category == "lighting" else "MEP_E_POWER"
            msp.add_line((bus_local, cy), (bus_local + 300, cy), dxfattribs={"layer": lay})
            blk_cb = "SYM_RCBO" if c.rcd_ma == 30 else "SYM_MCB"
            msp.add_blockref(blk_cb, (bus_local + 550, cy), dxfattribs={"layer": lay, "xscale": 0.95, "yscale": 0.95})
            rcd_t = f" 30mA" if c.rcd_ma == 30 else ""
            _add_text(msp, f"{c.circuit_id} [{c.phase}] {c.breaker_type} {c.in_a}A{rcd_t}", bus_local + 900, cy + 50, 155, lay)
            _add_text(msp, f"{c.cable_phase_mm2:g}mm2/D{c.conduit_mm} dU={c.total_delta_u_pct:.2f}% | {c.description[:22]}", bus_local + 900, cy - 220, 130, "MEP_TEXT")


def _draw_rooms_plan_mm(msp: Any, full_res: MEPFullDesignResult, story_idx: int, px: float, py: float) -> Tuple[float, float]:
    """Vẽ nền mặt bằng kiến trúc CAD chuẩn (tường đôi 200mm + trục bong bóng tròn + kích thước bao)."""
    mep_in = full_res.mep_input
    w_mm = mep_in.width_m * 1000.0
    l_mm = mep_in.length_m * 1000.0
    wt = 200.0

    # Tường bao đôi 200mm
    _add_rect(msp, px - wt, py - wt, px + w_mm + wt, py + l_mm + wt, "MEP_ARCH_WALL")
    _add_rect(msp, px, py, px + w_mm, py + l_mm, "MEP_ARCH_WALL")

    # Lưới trục + bong bóng trục tròn chuẩn TCVN
    for idx, gx in enumerate(mep_in.grid_x_m):
        xx = px + gx * 1000.0
        msp.add_line((xx, py - 900), (xx, py + l_mm + 700), dxfattribs={"layer": "MEP_GRID"})
        msp.add_circle((xx, py - 1250), radius=350, dxfattribs={"layer": "MEP_GRID"})
        _add_text(msp, str(idx + 1), xx - 110, py - 1370, 240, "MEP_DIM")
    for idx, gy in enumerate(mep_in.grid_y_m):
        yy = py + gy * 1000.0
        msp.add_line((px - 900, yy), (px + w_mm + 700, yy), dxfattribs={"layer": "MEP_GRID"})
        msp.add_circle((px - 1250, yy), radius=350, dxfattribs={"layer": "MEP_GRID"})
        _add_text(msp, chr(65 + idx), px - 1360, yy - 115, 240, "MEP_DIM")

    for r in mep_in.rooms:
        if r.story_index == story_idx:
            _add_rect(msp, px + r.x0_m * 1000.0, py + r.y0_m * 1000.0, px + r.x1_m * 1000.0, py + r.y1_m * 1000.0, "MEP_ARCH_WALL")
            _add_text(msp, f"{r.room_id} ({r.area_m2:.1f}m2)", px + r.x0_m * 1000.0 + 180, py + r.y1_m * 1000.0 - 420, 170, "MEP_TEXT")

    # Kích thước tổng thể
    msp.add_line((px, py + l_mm + 950), (px + w_mm, py + l_mm + 950), dxfattribs={"layer": "MEP_DIM"})
    _add_text(msp, f"B = {mep_in.width_m:.2f} m", px + w_mm * 0.35, py + l_mm + 1100, 220, "MEP_DIM")
    msp.add_line((px + w_mm + 950, py), (px + w_mm + 950, py + l_mm), dxfattribs={"layer": "MEP_DIM"})
    _add_text(msp, f"L = {mep_in.length_m:.2f} m", px + w_mm + 1150, py + l_mm * 0.5, 220, "MEP_DIM")
    return w_mm, l_mm


def _draw_elec_plans_sheet(msp: Any, full_res: MEPFullDesignResult, ox: float, oy: float, proj: str) -> None:
    mep_in = full_res.mep_input
    elec = full_res.electrical
    stories = sorted({r.story_index for r in mep_in.rooms if r.story_index >= 0})[:3]
    if not stories:
        stories = [0]
    w_mm = mep_in.width_m * 1000.0
    l_mm = mep_in.length_m * 1000.0
    sw = max(28000.0, len(stories) * (w_mm + 4600.0) + 9500.0)
    sh = max(21000.0, l_mm + 7500.0)
    _draw_sheet_frame(msp, ox, oy, sw, sh, "MEP-02", "MAT BANG CHIEU SANG, CONG TAC & O CAM DIEN", proj, "1/100")

    for idx, s_idx in enumerate(stories):
        px = ox + 3000.0 + idx * (w_mm + 4600.0)
        py = oy + 3600.0
        _draw_rooms_plan_mm(msp, full_res, s_idx, px, py)
        _add_text(msp, f"MAT BANG DIEN TANG {s_idx + 1} (CHIEU SANG + O CAM + DHKK)", px, py + l_mm + 1750, 260, "MEP_TITLE")

        from core.mep.mep_cad_placements import build_story_cad_placements

        cad_items = build_story_cad_placements(mep_in, full_res, s_idx)
        sym_to_blk = {
            "light_led": ("SYM_LIGHT_LED", "MEP_E_LIGHT"),
            "light_tube": ("SYM_LIGHT_TUBE", "MEP_E_LIGHT"),
            "sw_1way": ("SYM_SW_1WAY", "MEP_E_LIGHT"),
            "sw_2way": ("SYM_SW_2WAY", "MEP_E_LIGHT"),
            "sw_3way": ("SYM_SW_3WAY", "MEP_E_LIGHT"),
            "socket_double": ("SYM_SOCKET", "MEP_E_POWER"),
            "socket_wet": ("SYM_SOCKET_WP", "MEP_E_POWER"),
            "ac_unit": ("SYM_AC", "MEP_E_POWER"),
            "cooker": ("SYM_SOCKET_WP", "MEP_E_SLD"),
            "water_heater": ("SYM_SOCKET_WP", "MEP_E_POWER"),
            "washing_machine": ("SYM_SOCKET_WP", "MEP_E_POWER"),
            "db_panel": ("SYM_DB", "MEP_E_SLD"),
        }
        db_item = next((p for p in cad_items if p.get("symbol") == "db_panel"), None)
        dbx = px + (float(db_item["x_m"]) * 1000.0 if db_item else 300.0)
        dby = py + (float(db_item["y_m"]) * 1000.0 if db_item else l_mm * 0.5)
        prev_light = None
        for it in cad_items:
            sym_k = str(it.get("symbol", "") or "")
            blk_name, lay_name = sym_to_blk.get(sym_k, ("SYM_SOCKET", "MEP_E_POWER"))
            ix_mm = px + float(it.get("x_m", 0.0)) * 1000.0
            iy_mm = py + float(it.get("y_m", 0.0)) * 1000.0
            rot = float(it.get("rotation_deg", 0.0) or 0.0)
            msp.add_blockref(blk_name, (ix_mm, iy_mm), dxfattribs={"layer": lay_name, "rotation": rot})
            if sym_k == "db_panel":
                _add_text(msp, str(it.get("label", "DB")), ix_mm + 280, iy_mm - 90, 175, "MEP_E_SLD")
            elif sym_k in ("light_led", "light_tube"):
                if prev_light is not None:
                    msp.add_lwpolyline([prev_light, (prev_light[0], iy_mm), (ix_mm, iy_mm)], dxfattribs={"layer": "MEP_E_LIGHT"})
                prev_light = (ix_mm, iy_mm)
            elif not sym_k.startswith("sw_"):
                corr_x = px + (220.0 if float(it.get("x_m", 0.0)) <= mep_in.width_m * 0.55 else w_mm - 220.0)
                msp.add_lwpolyline([(dbx, dby), (corr_x, dby), (corr_x, iy_mm), (ix_mm, iy_mm)], dxfattribs={"layer": "MEP_E_POWER"})

    # Bảng ký hiệu quy ước Điện (LEGEND) góc phải trên
    _draw_legend_box(
        msp,
        ox + sw - 6900.0,
        oy + sh - 7800.0,
        "BANG KY HIEU QUY UOC DIEN (TCVN)",
        [
            ("SYM_DB", "Tu dien tang DB / Tong MSB (+1.50m)"),
            ("SYM_LIGHT_LED", "Den LED am tran / chieu sang"),
            ("SYM_SW_1WAY", "Cong tac 1 chieu (+1.20m)"),
            ("SYM_SW_2WAY", "Cong tac dao chieu cau thang (+1.20m)"),
            ("SYM_SOCKET", "O cam doi 2P+E (+0.40m)"),
            ("SYM_SOCKET_WP", "O cam chong am IP44 RCBO (+1.15m)"),
            ("SYM_AC", "Cap nguon dieu hoa 20A (+2.20m)"),
        ],
    )


def _draw_plumbing_plans_sheet(msp: Any, full_res: MEPFullDesignResult, ox: float, oy: float, proj: str) -> None:
    mep_in = full_res.mep_input
    w_mm = mep_in.width_m * 1000.0
    l_mm = mep_in.length_m * 1000.0
    sw = max(28000.0, 2 * (w_mm + 4800.0) + 9500.0)
    sh = max(21000.0, l_mm + 7500.0)
    _draw_sheet_frame(msp, ox, oy, sw, sh, "MEP-03", "MAT BANG CAP NUOC & THOAT NUOC", proj, "1/100")

    shafts = [n for n in mep_in.riser_nodes if n.node_type == "WATER_SHAFT"]
    sh_x = (shafts[0].x_m if shafts else mep_in.width_m - 0.30) * 1000.0
    sh_y = (shafts[0].y_m if shafts else mep_in.length_m * 0.50) * 1000.0

    # Khung trái: Cấp nước Tầng 1 (ống vuông góc)
    px1, py1 = ox + 3000.0, oy + 3600.0
    _draw_rooms_plan_mm(msp, full_res, 0, px1, py1)
    _add_text(msp, "MAT BANG CAP NUOC LANH (PPR PN16) & NONG (PN20)", px1, py1 + l_mm + 1750, 250, "MEP_W_COLD")
    _add_rect(msp, px1 + sh_x - 220, py1 + sh_y - 220, px1 + sh_x + 220, py1 + sh_y + 220, "MEP_W_COLD")
    msp.add_blockref("SYM_VALVE", (px1 + sh_x - 420, py1 + sh_y), dxfattribs={"layer": "MEP_W_COLD"})
    for r in mep_in.rooms:
        if r.story_index == 0 and r.fixtures:
            rx = px1 + 0.5 * (r.x0_m + r.x1_m) * 1000.0
            ry = py1 + 0.5 * (r.y0_m + r.y1_m) * 1000.0
            msp.add_lwpolyline([(px1 + sh_x, py1 + sh_y), (px1 + sh_x, ry), (rx, ry)], dxfattribs={"layer": "MEP_W_COLD"})
            if mep_in.has_solar_water_heater:
                msp.add_lwpolyline([(px1 + sh_x - 160, py1 + sh_y), (px1 + sh_x - 160, ry - 160), (rx - 160, ry - 160)], dxfattribs={"layer": "MEP_W_HOT"})

    # Khung phải: Thoát nước & Bể tự hoại 3 ngăn
    px2, py2 = px1 + w_mm + 4800.0, oy + 3600.0
    _draw_rooms_plan_mm(msp, full_res, 0, px2, py2)
    _add_text(msp, "MAT BANG THOAT NUOC DEN/XAM/MUA & BE TU HOAI", px2, py2 + l_mm + 1750, 250, "MEP_W_DRAIN_BLK")
    sp = full_res.drainage.septic_tank
    bx0 = px2 + max(300.0, w_mm * 0.5 - sp.width_m * 500.0)
    by0 = py2 + max(500.0, sh_y + 400.0)
    bmid_x = bx0 + sp.width_m * 500.0
    _add_rect(msp, bx0, by0, bx0 + sp.width_m * 1000.0, by0 + sp.length_m * 1000.0, "MEP_W_DRAIN_BLK")
    _add_text(msp, f"BE TU HOAI 3 NGAN ({sp.volume_useful_m3:.2f}m3)", bx0 + 120, by0 + 450, 165, "MEP_W_DRAIN_BLK")
    msp.add_lwpolyline([(px2 + sh_x, py2 + sh_y), (bmid_x, py2 + sh_y), (bmid_x, by0 + sp.length_m * 1000.0)], dxfattribs={"layer": "MEP_W_DRAIN_BLK"})
    msp.add_line((bmid_x, by0), (bmid_x, py2 - 450), dxfattribs={"layer": "MEP_W_DRAIN_BLK"})
    msp.add_line((px2 + sh_x - 220, py2 + sh_y), (px2 + sh_x - 220, py2 - 450), dxfattribs={"layer": "MEP_W_DRAIN_GRY"})
    msp.add_blockref("SYM_STORM", (px2 + 250, py2 + 250), dxfattribs={"layer": "MEP_W_STORM"})
    msp.add_blockref("SYM_STORM", (px2 + w_mm - 250, py2 + l_mm - 250), dxfattribs={"layer": "MEP_W_STORM"})
    msp.add_blockref("SYM_WC", (px2 + sh_x - 500, py2 + sh_y - 300), dxfattribs={"layer": "MEP_W_DRAIN_BLK"})
    msp.add_blockref("SYM_FD", (px2 + sh_x - 900, py2 + sh_y + 200), dxfattribs={"layer": "MEP_W_DRAIN_GRY"})

    _draw_legend_box(
        msp,
        ox + sw - 6900.0,
        oy + sh - 7300.0,
        "BANG KY HIEU CAP THOAT NUOC (TCVN)",
        [
            ("SYM_VALVE", "Van khoa tong PPR / Dong (VK)"),
            ("SYM_CHECK_VALVE", "Van 1 chieu la lat dong"),
            ("SYM_WC", "Bon cau - Ong thoat den uPVC D114"),
            ("SYM_FD", "Pheu thu san - Ong thoat xam D60/90"),
            ("SYM_STORM", "Truc thoat nuoc mua D90/114"),
        ],
    )


def _draw_riser_and_septic_sheet(msp: Any, full_res: MEPFullDesignResult, ox: float, oy: float, proj: str) -> None:
    mep_in = full_res.mep_input
    ws = full_res.water_supply
    dr = full_res.drainage
    sp = dr.septic_tank
    sw, sh = 26000.0, 21000.0
    _draw_sheet_frame(msp, ox, oy, sw, sh, "MEP-04", "TRUC DUNG CAP-THOAT NUOC & CHI TIET BE TU HOAI 3 NGAN", proj, "1/50")

    rx = ox + 2200.0
    ry = oy + 4600.0
    h_tot_mm = min(11500.0, mep_in.total_height_m * 700.0)
    msp.add_line((rx + 1500, ry), (rx + 1500, ry + h_tot_mm + 1200), dxfattribs={"layer": "MEP_W_COLD"})
    msp.add_line((rx + 2600, ry + 500), (rx + 2600, ry + h_tot_mm + 1000), dxfattribs={"layer": "MEP_W_HOT"})
    msp.add_line((rx + 5400, ry), (rx + 5400, ry + h_tot_mm), dxfattribs={"layer": "MEP_W_DRAIN_BLK"})
    msp.add_line((rx + 6600, ry), (rx + 6600, ry + h_tot_mm), dxfattribs={"layer": "MEP_W_DRAIN_GRY"})
    msp.add_line((rx + 7600, ry), (rx + 7600, ry + h_tot_mm + 1200), dxfattribs={"layer": "MEP_W_VENT"})
    msp.add_line((rx + 8800, ry), (rx + 8800, ry + h_tot_mm), dxfattribs={"layer": "MEP_W_STORM"})

    _add_rect(msp, rx + 600, ry + h_tot_mm + 1200, rx + 3600, ry + h_tot_mm + 2400, "MEP_W_COLD")
    _add_text(msp, f"BON MAI {ws.roof_tank.volume_l}L + NLMT {ws.solar_heater.volume_l}L", rx + 700, ry + h_tot_mm + 1650, 185, "MEP_W_COLD")
    _add_rect(msp, rx + 600, ry - 1500, rx + 3600, ry - 200, "MEP_W_COLD")
    _add_text(msp, f"BE NGAM {ws.underground_tank.volume_m3:.1f}m3", rx + 850, ry - 950, 185, "MEP_W_COLD")

    # Chi tiết Bể tự hoại 3 ngăn (Mặt bằng + Mặt cắt 1-1 có Tê giảm chấn & lỗ thông)
    sc = 2500.0
    sx = ox + 13800.0
    sy = oy + 11800.0
    l_mm = sp.length_m * sc
    w_mm = sp.width_m * sc
    h_mm = sp.total_depth_m * sc
    l1, l2, _ = [v * sc for v in sp.chamber_lengths_m]

    _add_rect(msp, sx - 250, sy - 250, sx + l_mm + 250, sy + w_mm + 250, "MEP_ARCH_WALL")
    _add_rect(msp, sx, sy, sx + l_mm, sy + w_mm, "MEP_W_DRAIN_BLK")
    msp.add_line((sx + l1, sy), (sx + l1, sy + w_mm), dxfattribs={"layer": "MEP_W_DRAIN_BLK"})
    msp.add_line((sx + l1 + l2, sy), (sx + l1 + l2, sy + w_mm), dxfattribs={"layer": "MEP_W_DRAIN_BLK"})
    _add_text(msp, f"MAT BANG BE TU HOAI 3 NGAN ({sp.length_m}x{sp.width_m}m, Vu={sp.volume_useful_m3}m3)", sx, sy + w_mm + 520, 210, "MEP_TITLE")

    sy2 = oy + 4600.0
    _add_rect(msp, sx - 250, sy2 - 250, sx + l_mm + 250, sy2 + h_mm + 250, "MEP_ARCH_WALL")
    _add_rect(msp, sx, sy2, sx + l_mm, sy2 + h_mm, "MEP_W_DRAIN_BLK")
    msp.add_line((sx, sy2 + sp.water_depth_m * sc), (sx + l_mm, sy2 + sp.water_depth_m * sc), dxfattribs={"layer": "MEP_W_COLD"})
    msp.add_line((sx + l1, sy2), (sx + l1, sy2 + h_mm - 300), dxfattribs={"layer": "MEP_W_DRAIN_BLK"})
    msp.add_line((sx + l1 + l2, sy2), (sx + l1 + l2, sy2 + h_mm - 300), dxfattribs={"layer": "MEP_W_DRAIN_BLK"})
    # Tê giảm chấn vào & ra + Thông hơi D60
    hw_mm = sp.water_depth_m * sc
    msp.add_lwpolyline([(sx - 900, sy2 + hw_mm + 200), (sx + 380, sy2 + hw_mm + 200), (sx + 380, sy2 + hw_mm - 750)], dxfattribs={"layer": "MEP_W_DRAIN_BLK"})
    msp.add_lwpolyline([(sx + l_mm - 380, sy2 + hw_mm - 750), (sx + l_mm - 380, sy2 + hw_mm), (sx + l_mm + 900, sy2 + hw_mm)], dxfattribs={"layer": "MEP_W_DRAIN_GRY"})
    msp.add_line((sx + 0.5 * l1, sy2 + h_mm), (sx + 0.5 * l1, sy2 + h_mm + 1400), dxfattribs={"layer": "MEP_W_VENT"})
    _add_text(msp, f"MAT CAT DOC 1-1: H_nuoc={sp.water_depth_m}m, H_tong={sp.total_depth_m}m, Thong hoi D{sp.vent_dn_mm}", sx, sy2 - 680, 195, "MEP_DIM")


def _draw_special_wiring_sheet(msp: Any, full_res: MEPFullDesignResult, ox: float, oy: float, proj: str) -> None:
    """Bản vẽ MEP-05: Chi tiết đấu nối Công tắc đảo chiều cầu thang + Bồn mái/Bơm/2 Phao/NLMT + RCBO 30mA."""
    ws = full_res.water_supply
    sw, sh = 26000.0, 21000.0
    _draw_sheet_frame(msp, ox, oy, sw, sh, "MEP-05", "CHI TIET DAU NOI DAC BIET (CAU THANG, BOM-BON MAI, RCBO 30MA)", proj, "KTL")

    # 1. NỬA TRÁI TRÊN: SƠ ĐỒ ĐẤU CÔNG TẮC ĐẢO CHIỀU CẦU THANG (2 VỊ TRÍ)
    x0, y0 = ox + 1200.0, oy + 12200.0
    _add_rect(msp, x0, y0, x0 + 11400.0, y0 + 6800.0, "MEP_LEGEND")
    _add_text(msp, "1. DAU NOI CONG TAC DAO CHIEU CAU THANG (2 VI TRI - 2 CT 3 CUC)", x0 + 300, y0 + 6250, 215, "MEP_TITLE")
    _add_rect(msp, x0 + 400, y0 + 3800, x0 + 2100, y0 + 5400, "MEP_E_SLD")
    _add_text(msp, "DB MCB 10A", x0 + 520, y0 + 4550, 175, "MEP_E_SLD")
    _add_rect(msp, x0 + 3000, y0 + 1800, x0 + 5000, y0 + 3600, "MEP_E_LIGHT")
    _add_text(msp, "CT1 (3 CUC) T1", x0 + 3150, y0 + 2950, 170, "MEP_TEXT")
    _add_rect(msp, x0 + 6500, y0 + 1800, x0 + 8500, y0 + 3600, "MEP_E_LIGHT")
    _add_text(msp, "CT2 (3 CUC) T2", x0 + 6650, y0 + 2950, 170, "MEP_TEXT")
    msp.add_blockref("SYM_LIGHT_LED", (x0 + 10100, y0 + 3600), dxfattribs={"layer": "MEP_E_LIGHT", "xscale": 2.2, "yscale": 2.2})
    # Dây pha L, trung tính N, 2 dây đảo chiều T1/T2, dây khiển L'
    msp.add_lwpolyline([(x0 + 2100, y0 + 4700), (x0 + 2600, y0 + 4700), (x0 + 2600, y0 + 2700), (x0 + 3000, y0 + 2700)], dxfattribs={"layer": "MEP_E_SLD"})
    msp.add_line((x0 + 5000, y0 + 3100), (x0 + 6500, y0 + 3100), dxfattribs={"layer": "MEP_WIRE_SPEC"})
    msp.add_line((x0 + 5000, y0 + 2250), (x0 + 6500, y0 + 2250), dxfattribs={"layer": "MEP_WIRE_SPEC"})
    msp.add_lwpolyline([(x0 + 8500, y0 + 2700), (x0 + 10100, y0 + 2700), (x0 + 10100, y0 + 3220)], dxfattribs={"layer": "MEP_E_LIGHT"})
    msp.add_lwpolyline([(x0 + 2100, y0 + 4200), (x0 + 10100, y0 + 4200), (x0 + 10100, y0 + 3980)], dxfattribs={"layer": "MEP_W_COLD"})
    _add_text(msp, "GHI CHU: L->C(CT1), L1-L1 & L2-L2, C(CT2)->DEN->N | DAY Cu/PVC 1.5mm2 / ONG D20", x0 + 350, y0 + 600, 155, "MEP_TEXT")

    # 2. NỬA TRÁI DƯỚI: ĐẤU NỐI AN TOÀN KHU ẨM ƯỚT QUA RCBO 30mA + ĐẲNG THẾ PE
    y1 = oy + 4200.0
    _add_rect(msp, x0, y1, x0 + 11400.0, y1 + 7200.0, "MEP_LEGEND")
    _add_text(msp, "2. DAU NOI KHU AM UOT (WC / BINH NONG LANH / MAY GIAT) - RCBO 30mA", x0 + 300, y1 + 6600, 205, "MEP_TITLE")
    _add_rect(msp, x0 + 400, y1 + 2600, x0 + 2800, y1 + 5200, "MEP_E_SLD")
    _add_text(msp, "DB: RCBO 20A/30mA", x0 + 520, y1 + 4300, 165, "MEP_E_SLD")
    msp.add_blockref("SYM_RCBO", (x0 + 3500, y1 + 4400), dxfattribs={"layer": "MEP_E_SLD", "xscale": 1.4, "yscale": 1.4})
    _add_rect(msp, x0 + 4500, y1 + 3100, x0 + 6800, y1 + 5000, "MEP_E_LIGHT")
    _add_text(msp, "CT 2P 20A NGOAI WC", x0 + 4650, y1 + 4050, 155, "MEP_TEXT")
    _add_rect(msp, x0 + 7900, y1 + 3100, x0 + 10900, y1 + 5200, "MEP_W_COLD")
    _add_text(msp, "BINH NONG LANH 2.5kW", x0 + 8100, y1 + 4150, 165, "MEP_TEXT")
    msp.add_line((x0 + 2800, y1 + 4400), (x0 + 4500, y1 + 4400), dxfattribs={"layer": "MEP_E_SLD"})
    msp.add_line((x0 + 6800, y1 + 4400), (x0 + 7900, y1 + 4400), dxfattribs={"layer": "MEP_E_SLD"})
    msp.add_line((x0 + 2800, y1 + 3700), (x0 + 7900, y1 + 3700), dxfattribs={"layer": "MEP_W_COLD"})
    msp.add_lwpolyline([(x0 + 2800, y1 + 2800), (x0 + 9400, y1 + 2800), (x0 + 9400, y1 + 3100)], dxfattribs={"layer": "MEP_E_GROUND"})
    msp.add_blockref("SYM_GROUND", (x0 + 9400, y1 + 2150), dxfattribs={"layer": "MEP_E_GROUND", "xscale": 1.2, "yscale": 1.2})
    _add_text(msp, "QCVN 12:2014: CAP 2x2.5 + 1x2.5E | NOI DANG THE VO THIET BI VE BAI TIEP DIA PE", x0 + 350, y1 + 650, 155, "MEP_TEXT")

    # 3. NỬA PHẢI: SƠ ĐỒ ĐẤU NỐI BỂ NGẦM – BƠM ĐẨY – 2 PHAO ĐIỆN 12V – BỒN MÁI – NLMT – BƠM TĂNG ÁP
    xr, yr = ox + 13200.0, oy + 4200.0
    _add_rect(msp, xr, yr, xr + 11600.0, yr + 14800.0, "MEP_LEGEND")
    _add_text(msp, "3. CUM BE NGAM - BOM DAY - 2 PHAO 12V - BON MAI - NLMT - TANG AP", xr + 300, yr + 14200, 200, "MEP_TITLE")
    # Bồn mái & NLMT trên đỉnh
    _add_rect(msp, xr + 1400, yr + 10600, xr + 4900, yr + 13200, "MEP_W_COLD")
    _add_text(msp, f"BON MAI {ws.roof_tank.volume_l}L + PHAO TREN", xr + 1550, yr + 11850, 165, "MEP_W_COLD")
    _add_rect(msp, xr + 6600, yr + 10300, xr + 10400, yr + 12300, "MEP_W_HOT")
    _add_text(msp, f"MAY NLMT {ws.solar_heater.volume_l}L (PN20)", xr + 6850, yr + 11250, 165, "MEP_W_HOT")
    # Van 1 chiều giữa Bồn mái -> NLMT & ống thông hơi NLMT
    msp.add_line((xr + 4900, yr + 11100), (xr + 6600, yr + 11100), dxfattribs={"layer": "MEP_W_COLD"})
    msp.add_blockref("SYM_CHECK_VALVE", (xr + 5750, yr + 11100), dxfattribs={"layer": "MEP_W_COLD", "xscale": 1.3, "yscale": 1.3})
    msp.add_line((xr + 8500, yr + 12300), (xr + 8500, yr + 13700), dxfattribs={"layer": "MEP_W_HOT"})
    _add_text(msp, "THONG HOI NLMT (+300mm)", xr + 8650, yr + 13350, 145, "MEP_W_HOT")
    # Bơm đẩy + Rơ-le 12V + Bể ngầm bên dưới
    _add_rect(msp, xr + 800, yr + 1200, xr + 4500, yr + 3400, "MEP_W_COLD")
    _add_text(msp, f"BE NGAM {ws.underground_tank.volume_m3:.1f}m3 + PHAO DUOI", xr + 950, yr + 2250, 160, "MEP_W_COLD")
    msp.add_circle((xr + 5800, yr + 4700), radius=650, dxfattribs={"layer": "MEP_E_GROUND"})
    _add_text(msp, "BOM DAY", xr + 5300, yr + 4600, 165, "MEP_E_GROUND")
    _add_rect(msp, xr + 7200, yr + 3900, xr + 11000, yr + 5900, "MEP_WIRE_SPEC")
    _add_text(msp, "RO-LE PHAO 12V/24V", xr + 7450, yr + 5200, 165, "MEP_WIRE_SPEC")
    _add_text(msp, "CHONG TRAN + CHONG CAN", xr + 7450, yr + 4550, 145, "MEP_TEXT")
    # Tuyến hút, đẩy & dây tín hiệu phao
    msp.add_lwpolyline([(xr + 3800, yr + 2400), (xr + 3800, yr + 4700), (xr + 5150, yr + 4700)], dxfattribs={"layer": "MEP_E_GROUND"})
    msp.add_lwpolyline([(xr + 5800, yr + 5350), (xr + 5800, yr + 7600), (xr + 900, yr + 7600), (xr + 900, yr + 12400), (xr + 1400, yr + 12400)], dxfattribs={"layer": "MEP_E_GROUND"})
    msp.add_lwpolyline([(xr + 4500, yr + 2900), (xr + 8400, yr + 2900), (xr + 8400, yr + 3900)], dxfattribs={"layer": "MEP_WIRE_SPEC"})
    msp.add_lwpolyline([(xr + 3400, yr + 13200), (xr + 3400, yr + 13750), (xr + 9400, yr + 13750), (xr + 9400, yr + 5900)], dxfattribs={"layer": "MEP_WIRE_SPEC"})


def export_mep_dxf_bytes(full_res: MEPFullDesignResult, info: Optional[Any] = None) -> bytes:
    """Xuất trọn bộ 5 bản vẽ MEP chuẩn AutoCAD Điện–Nước Việt Nam ra tệp .dxf (UTF-8 bytes)."""
    doc = ezdxf.new("R2010")
    for ltype in ("DASHED", "CENTER"):
        if ltype not in doc.linetypes:
            pattern = [0.6, 0.4, -0.2] if ltype == "DASHED" else [1.2, 0.8, -0.15, 0.1, -0.15]
            doc.linetypes.add(ltype, pattern=pattern)
    for lname, (col, ltype) in MEP_DXF_LAYERS.items():
        if lname not in doc.layers:
            doc.layers.add(lname, color=col, linetype=ltype, lineweight=_LAYER_LINEWEIGHT.get(lname, 18))

    _register_mep_blocks(doc)
    msp = doc.modelspace()
    proj = str(getattr(info, "project_name", None) or full_res.mep_input.project_name or "DU AN MEP")
    _draw_sld_sheet(msp, full_res, 0.0, 0.0, proj)
    _draw_elec_plans_sheet(msp, full_res, 36000.0, 0.0, proj)
    _draw_plumbing_plans_sheet(msp, full_res, 76000.0, 0.0, proj)
    _draw_riser_and_septic_sheet(msp, full_res, 116000.0, 0.0, proj)
    _draw_special_wiring_sheet(msp, full_res, 148000.0, 0.0, proj)

    s_buf = io.StringIO()
    doc.write(s_buf)
    return s_buf.getvalue().encode("utf-8")
