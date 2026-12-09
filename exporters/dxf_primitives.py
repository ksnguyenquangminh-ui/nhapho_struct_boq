"""Primitives vẽ CAD AutoCAD (.dxf): Layer, Dim 45°, Mặt bằng lưới trục, Dầm, Cột, Thang, Móng & Bảng BBS."""

import logging
import math
import unicodedata
from typing import (
    Optional,
    Tuple,
)

import ezdxf
from ezdxf.enums import TextEntityAlignment

from models.project_model import ProjectInfo, make_column_axis_id

logger = logging.getLogger(__name__)


def _cad_text(text: str) -> str:
    """Chuyển chuỗi sang ASCII không dấu chuẩn font SHX AutoCAD (Ø -> D, đ -> d)."""
    s = str(text or "").replace("Ø", "D").replace("ø", "d").replace("×", "x").replace("–", "-").replace("—", "-")
    s = s.replace("đ", "d").replace("Đ", "D").replace("²", "2").replace("³", "3")
    nfd = unicodedata.normalize("NFD", s)
    clean = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in clean).strip()


def _setup_layers(doc) -> None:
    """Thiết lập hệ layer & bề rộng nét (lineweight — đơn vị 1/100 mm) chuẩn bản vẽ thi công TCVN."""
    layers = [
        ("GRID", 8, "CENTER", 13),            # Xám, nét tâm trục 0.13mm
        ("CONCRETE", 7, "CONTINUOUS", 35),    # Nét bao bê tông & dầm lưới 0.35mm
        ("TIE_BEAM", 40, "CONTINUOUS", 35),   # Cam vàng, hệ Giằng móng / Đà kiềng Tầng 1
        ("SEC_BEAM", 4, "DASHED", 25),        # Xanh lơ, dầm phụ DP 0.25mm
        ("STAIR", 6, "CONTINUOUS", 25),       # Tím hồng, ô cầu thang bộ & bậc thang
        ("REBAR", 1, "CONTINUOUS", 50),       # Đỏ, cốt thép chịu lực 0.50mm
        ("REBAR_EXTRA", 30, "CONTINUOUS", 40),# Cam, cốt thép tăng cường / mũ gối 0.40mm
        ("SLAB_REBAR", 140, "CONTINUOUS", 35),# Xanh dương nhạt, thép sàn lớp dưới
        ("STIRRUP", 5, "CONTINUOUS", 25),     # Xanh dương, cốt thép đai 0.25mm
        ("HATCH", 252, "CONTINUOUS", 9),      # Nét gạch mặt cắt / BT lót 0.09mm
        ("CALLOUT", 2, "CONTINUOUS", 18),     # Vòng tròn số hiệu thanh thép & cao độ
        ("DIM", 9, "CONTINUOUS", 13),         # Đường kích thước 45° 0.13mm
        ("TEXT", 3, "CONTINUOUS", 18),        # Xanh lá, ghi chú kỹ thuật
        ("TITLE", 2, "CONTINUOUS", 25),       # Vàng, tiêu đề bản vẽ
        ("TITLEBLOCK", 7, "CONTINUOUS", 35),  # Khung tên & khung bản vẽ
        ("FOUND", 32, "CONTINUOUS", 35),      # Nét bê tông móng & tường chắn đất 0.35mm
        ("BEAM", 7, "CONTINUOUS", 35),        # Nét bao dầm / dầm chuyển 0.35mm
        ("SLAB", 142, "CONTINUOUS", 25),      # Nét bản sàn 0.25mm
        ("BORDER", 7, "CONTINUOUS", 50),      # Khung viền tờ bản vẽ A3/A2 0.50mm
    ]
    if "CENTER" not in doc.linetypes:
        doc.linetypes.add("CENTER", pattern=[1.25, 0.75, -0.125, 0.125, -0.125])
    if "DASHED" not in doc.linetypes:
        doc.linetypes.add("DASHED", pattern=[0.75, 0.5, -0.25])
    for name, color, ltype, lw in layers:
        if name not in doc.layers:
            doc.layers.add(
                name,
                color=color,
                linetype=ltype if ltype in doc.linetypes else "CONTINUOUS",
                lineweight=lw,
            )
    if "TCVN_STYLE" not in doc.styles:
        try:
            doc.styles.add("TCVN_STYLE", font="simplex.shx")
        except Exception as exc:
            logger.warning("Không thể khởi tạo TextStyle TCVN_STYLE trong DXF: %s", exc)
    if "TCVN_DIM" not in doc.dimstyles:
        try:
            ds = doc.dimstyles.new("TCVN_DIM")
            ds.dxf.dimtxt = 140.0
            ds.dxf.dimasz = 85.0
            ds.dxf.dimdec = 0
            ds.dxf.dimtad = 1
            ds.dxf.dimtih = 0
            ds.dxf.dimtoh = 0
            ds.dxf.dimexe = 100.0
            ds.dxf.dimexo = 80.0
            ds.set_arrows(blk=ezdxf.ARROWS.architectural_tick)
        except Exception as exc:
            logger.warning("Không thể khởi tạo DimStyle TCVN_DIM trong DXF: %s", exc)


def _add_bar_callout_dxf(
    msp,
    x_pt: float,
    y_pt: float,
    x_tag: float,
    y_tag: float,
    mark_no: str,
    note: str,
    r: float = 95.0,
    anchor_style: str = "dot",
) -> None:
    """Vẽ ký hiệu số hiệu thanh thép chuẩn TCVN 6084:2012: điểm neo + đường dẫn dừng biên vòng tròn + chân đỡ chữ."""
    if str(anchor_style).lower() == "tick45":
        tk = r * 0.45
        msp.add_line((x_pt - tk, y_pt - tk), (x_pt + tk, y_pt + tk), dxfattribs={"layer": "REBAR"})
    else:
        msp.add_circle((x_pt, y_pt), max(14.0, r * 0.18), dxfattribs={"layer": "REBAR"})
    dist = math.hypot(x_tag - x_pt, y_tag - y_pt)
    if dist > r + 1e-3:
        ux, uy = (x_tag - x_pt) / dist, (y_tag - y_pt) / dist
        msp.add_line((x_pt, y_pt), (x_tag - ux * r, y_tag - uy * r), dxfattribs={"layer": "CALLOUT"})
    msp.add_circle((x_tag, y_tag), r, dxfattribs={"layer": "CALLOUT"})
    _add_label(msp, str(mark_no), x_tag, y_tag, height=r * 1.05, layer="CALLOUT")
    if note:
        sgn = 1.0 if x_tag >= x_pt else -1.0
        shelf_len = max(r * 2.4, len(str(note)) * 62.0)
        x_sh0 = x_tag + sgn * r
        msp.add_line((x_sh0, y_tag), (x_sh0 + sgn * shelf_len, y_tag), dxfattribs={"layer": "CALLOUT"})
        align = TextEntityAlignment.BOTTOM_LEFT if sgn > 0 else TextEntityAlignment.BOTTOM_RIGHT
        _add_label(msp, note, x_sh0 + sgn * (r * 0.25), y_tag + r * 0.22, height=95.0, layer="TEXT", align=align)


def _add_level_symbol_dxf(msp, x: float, y: float, elev_str: str, size: float = 160.0) -> None:
    """Vẽ ký hiệu cao độ tam giác chuẩn TCVN (VD: +-0.000, -1.500)."""
    msp.add_lwpolyline([(x, y), (x - size * 0.65, y + size), (x + size * 0.65, y + size), (x, y)], dxfattribs={"layer": "CALLOUT"})
    msp.add_line((x - size * 0.65, y + size), (x + size * 5.2, y + size), dxfattribs={"layer": "CALLOUT"})
    _add_label(msp, elev_str, x + size * 0.85, y + size * 1.55, height=105.0, layer="CALLOUT", align=TextEntityAlignment.MIDDLE_LEFT)


def _add_rect(msp, x0: float, y0: float, x1: float, y1: float, layer: str) -> None:
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    msp.add_lwpolyline(pts, dxfattribs={"layer": layer})


def _add_label(
    msp,
    text: str,
    x: float,
    y: float,
    height: float = 120.0,
    layer: str = "TEXT",
    align: TextEntityAlignment = TextEntityAlignment.MIDDLE_CENTER,
    rotation: float = 0.0,
) -> None:
    msp.add_text(
        _cad_text(text),
        dxfattribs={"layer": layer, "height": height, "rotation": rotation},
    ).set_placement((x, y), align=align)


def _add_dim_h(msp, x0: float, x1: float, y_dim: float, y_ref: float, tick: float = 90.0, txt_h: float = 150.0, value_override: Optional[str] = None) -> None:
    """Vẽ đường kích thước ngang chuẩn CAD kèm gạch chéo 45° (đơn vị mm; hỗ trợ value_override cho mặt cắt phóng tỷ lệ)."""
    if abs(x1 - x0) <= 1.0:
        return
    ext = tick * 1.1 if y_dim >= y_ref else -tick * 1.1
    msp.add_line((x0, y_ref), (x0, y_dim + ext), dxfattribs={"layer": "DIM"})
    msp.add_line((x1, y_ref), (x1, y_dim + ext), dxfattribs={"layer": "DIM"})
    msp.add_line((x0 - tick, y_dim), (x1 + tick, y_dim), dxfattribs={"layer": "DIM"})
    msp.add_line((x0 - tick * 0.65, y_dim - tick * 0.65), (x0 + tick * 0.65, y_dim + tick * 0.65), dxfattribs={"layer": "DIM"})
    msp.add_line((x1 - tick * 0.65, y_dim - tick * 0.65), (x1 + tick * 0.65, y_dim + tick * 0.65), dxfattribs={"layer": "DIM"})
    lbl_y = y_dim + (txt_h * 0.95 if y_dim >= y_ref else -txt_h * 0.95)
    dim_txt = str(value_override) if value_override is not None else f"{int(round(abs(x1 - x0)))}"
    _add_label(msp, dim_txt, 0.5 * (x0 + x1), lbl_y, height=txt_h, layer="DIM")


def _add_dim_v(msp, y0: float, y1: float, x_dim: float, x_ref: float, tick: float = 90.0, txt_h: float = 150.0, value_override: Optional[str] = None) -> None:
    """Vẽ đường kích thước đứng chuẩn CAD kèm gạch chéo 45° (đơn vị mm; hỗ trợ value_override cho mặt cắt phóng tỷ lệ)."""
    if abs(y1 - y0) <= 1.0:
        return
    ext = tick * 1.1 if x_dim >= x_ref else -tick * 1.1
    msp.add_line((x_ref, y0), (x_dim + ext, y0), dxfattribs={"layer": "DIM"})
    msp.add_line((x_ref, y1), (x_dim + ext, y1), dxfattribs={"layer": "DIM"})
    msp.add_line((x_dim, y0 - tick), (x_dim, y1 + tick), dxfattribs={"layer": "DIM"})
    msp.add_line((x_dim - tick * 0.65, y0 - tick * 0.65), (x_dim + tick * 0.65, y0 + tick * 0.65), dxfattribs={"layer": "DIM"})
    msp.add_line((x_dim - tick * 0.65, y1 - tick * 0.65), (x_dim + tick * 0.65, y1 + tick * 0.65), dxfattribs={"layer": "DIM"})
    lbl_x = x_dim + (txt_h * 1.1 if x_dim >= x_ref else -txt_h * 1.1)
    dim_txt = str(value_override) if value_override is not None else f"{int(round(abs(y1 - y0)))}"
    _add_label(msp, dim_txt, lbl_x, 0.5 * (y0 + y1), height=txt_h, layer="DIM", rotation=90.0)


def _draw_stairwell_dxf(
    msp,
    sx0: float,
    sy0: float,
    sx1: float,
    sy1: float,
    span_dir: str,
    waist_mm: int,
    stair_type_code: str = "2_ve_chu_U",
) -> None:
    """Vẽ ô cầu thang bộ trên Mặt bằng DXF (tọa độ mm) đúng hình học theo cả 5 dạng thang."""
    lx = sx1 - sx0
    ly = sy1 - sy0
    if lx <= 100.0 or ly <= 100.0:
        return

    _add_rect(msp, sx0, sy0, sx1, sy1, "STAIR")
    sd = str(span_dir or "Y").upper()
    stc = str(stair_type_code or "2_ve_chu_U")
    tag_map = {
        "2_ve_chu_U": "2VE-U",
        "1_ve_thang": "1VE-I",
        "2_ve_chu_L": "2VE-L",
        "3_ve_chu_U": "3VE-U",
        "ban_gap_khuc": "ZICZAC",
    }

    if stc == "1_ve_thang":
        n_t = 9
        if sd == "Y":
            for i in range(n_t):
                yt = sy0 + (0.08 + 0.84 * i / max(n_t - 1, 1)) * ly
                msp.add_line((sx0 + 0.04 * lx, yt), (sx1 - 0.04 * lx, yt), dxfattribs={"layer": "STAIR"})
        else:
            for i in range(n_t):
                xt = sx0 + (0.08 + 0.84 * i / max(n_t - 1, 1)) * lx
                msp.add_line((xt, sy0 + 0.04 * ly), (xt, sy1 - 0.04 * ly), dxfattribs={"layer": "STAIR"})
    elif stc == "2_ve_chu_L":
        xm, yl = sx0 + 0.44 * lx, sy1 - 0.42 * ly
        msp.add_line((xm, sy0), (xm, sy1), dxfattribs={"layer": "STAIR"})
        msp.add_line((sx0, yl), (sx1, yl), dxfattribs={"layer": "STAIR"})
        for i in range(6):
            yt = sy0 + (0.08 + 0.82 * i / 5.0) * (yl - sy0)
            msp.add_line((sx0 + 0.03 * lx, yt), (xm - 0.02 * lx, yt), dxfattribs={"layer": "STAIR"})
            xt = xm + (0.08 + 0.82 * i / 5.0) * (sx1 - xm)
            msp.add_line((xt, yl + 0.02 * ly), (xt, sy1 - 0.03 * ly), dxfattribs={"layer": "STAIR"})
    elif stc == "3_ve_chu_U":
        vx0, vx1, vy1 = sx0 + 0.28 * lx, sx1 - 0.28 * lx, sy1 - 0.28 * ly
        _add_rect(msp, vx0, sy0, vx1, vy1, "STAIR")
        msp.add_line((vx0, sy0), (vx1, vy1), dxfattribs={"layer": "STAIR"})
        msp.add_line((vx0, vy1), (vx1, sy0), dxfattribs={"layer": "STAIR"})
        for i in range(6):
            yt = sy0 + (0.08 + 0.82 * i / 5.0) * (vy1 - sy0)
            msp.add_line((sx0 + 0.02 * lx, yt), (vx0 - 0.02 * lx, yt), dxfattribs={"layer": "STAIR"})
            msp.add_line((vx1 + 0.02 * lx, yt), (sx1 - 0.02 * lx, yt), dxfattribs={"layer": "STAIR"})
    else:
        n_treads = 7
        if sd == "Y":
            xm = 0.5 * (sx0 + sx1)
            y_a, y_b = sy0 + 0.12 * ly, sy1 - 0.24 * ly
            msp.add_line((sx0, y_b), (sx1, y_b), dxfattribs={"layer": "STAIR"})
            msp.add_line((xm, sy0), (xm, y_b), dxfattribs={"layer": "STAIR"})
            step_y = (y_b - y_a) / max(n_treads - 1, 1)
            for i in range(n_treads):
                yt = y_a + i * step_y
                msp.add_line((sx0 + 0.04 * lx, yt), (sx1 - 0.04 * lx, yt), dxfattribs={"layer": "STAIR"})
        else:
            ym = 0.5 * (sy0 + sy1)
            x_a, x_b = sx0 + 0.12 * lx, sx1 - 0.24 * lx
            msp.add_line((x_b, sy0), (x_b, sy1), dxfattribs={"layer": "STAIR"})
            msp.add_line((sx0, ym), (x_b, ym), dxfattribs={"layer": "STAIR"})
            step_x = (x_b - x_a) / max(n_treads - 1, 1)
            for i in range(n_treads):
                xt = x_a + i * step_x
                msp.add_line((xt, sy0 + 0.04 * ly), (xt, sy1 - 0.04 * ly), dxfattribs={"layer": "STAIR"})

    _add_label(
        msp,
        f"THANG {tag_map.get(stc, '2VE-U')} ({sd}) hs={waist_mm}",
        0.5 * (sx0 + sx1),
        0.5 * (sy0 + sy1),
        height=135.0,
        layer="STAIR",
    )


def _draw_grid_plan(msp, info: ProjectInfo, col_b_mm: int, col_h_mm: int) -> Tuple[float, float, float]:
    """
    Vẽ mặt bằng lưới trục, định vị cột, dầm 2 nét, dầm phụ DP, ban công, ô cầu thang & đường Dim 45°.
    Trả về (right_x, y_min_bound, y_max_bound).
    """
    info.ensure_story_layouts()
    x_coords = [round(v * 1000.0, 1) for v in info.grid.x_coords_m]
    y_coords = [round(v * 1000.0, 1) for v in info.grid.y_coords_m]

    max_x, max_y = x_coords[-1], y_coords[-1]
    max_fc_mm = max((max(0.0, float(s.front_cantilever_m)) * 1000.0 for s in info.stories), default=0.0)
    max_rc_mm = max((max(0.0, float(s.rear_cantilever_m)) * 1000.0 for s in info.stories), default=0.0)
    max_lc_mm = max((max(0.0, float(getattr(s, "left_cantilever_m", 0.0) or 0.0)) * 1000.0 for s in info.stories), default=0.0)
    max_rrc_mm = max((max(0.0, float(getattr(s, "right_cantilever_m", 0.0) or 0.0)) * 1000.0 for s in info.stories), default=0.0)

    x_min_struct = -max_lc_mm
    x_max_struct = max_x + max_rrc_mm
    y_min_struct = -max_fc_mm
    y_max_struct = max_y + max_rc_mm
    ext = 1500.0
    bubble_r = 280.0

    # 1. Trục đứng X (1, 2, 3...) & Trục ngang Y (A, B, C...)
    for x, lbl in zip(x_coords, info.grid.x_labels):
        msp.add_line((x, y_min_struct - ext), (x, y_max_struct + ext), dxfattribs={"layer": "GRID"})
        msp.add_circle((x, y_max_struct + ext + bubble_r), bubble_r, dxfattribs={"layer": "GRID"})
        _add_label(msp, lbl, x, y_max_struct + ext + bubble_r, height=220.0, layer="TITLE")

    for y, lbl in zip(y_coords, info.grid.y_labels):
        msp.add_line((x_min_struct - ext, y), (x_max_struct + ext, y), dxfattribs={"layer": "GRID"})
        msp.add_circle((x_min_struct - ext - bubble_r, y), bubble_r, dxfattribs={"layer": "GRID"})
        _add_label(msp, lbl, x_min_struct - ext - bubble_r, y, height=220.0, layer="TITLE")

    # 2. Vẽ dầm lưới 2 nét đúng tọa độ căn biên SSOT (Dầm biên ép phẳng mép ngoài / Dầm giữa tâm trục)
    from core.geometry.layout_resolver import resolve_beam_placement, resolve_column_placement

    t1_story_b = info.stories[0] if info.stories else None
    ref_grid_beams = [b for b in (t1_story_b.beams if t1_story_b else []) if b.active and not b.is_secondary]
    if ref_grid_beams:
        for bm in ref_grid_beams:
            pl_b = resolve_beam_placement(
                info,
                float(bm.x1_m),
                float(bm.y1_m),
                float(bm.x2_m),
                float(bm.y2_m),
                b_mm=int(bm.b_mm or 200),
                position_role=str(getattr(bm, "position_role", "") or ""),
                is_secondary=False,
            )
            bx0, by0, bx1, by1 = [round(v * 1000.0, 1) for v in pl_b["bbox_2d"]]
            if pl_b["orientation"] == "X":
                msp.add_line((bx0, by0), (bx1, by0), dxfattribs={"layer": "CONCRETE"})
                msp.add_line((bx0, by1), (bx1, by1), dxfattribs={"layer": "CONCRETE"})
            else:
                msp.add_line((bx0, by0), (bx0, by1), dxfattribs={"layer": "CONCRETE"})
                msp.add_line((bx1, by0), (bx1, by1), dxfattribs={"layer": "CONCRETE"})
    else:
        bw_mm = max(160, int(info.preliminary.main_beam_b_mm or 200))
        for y_m in info.grid.y_coords_m:
            pl_b = resolve_beam_placement(info, 0.0, float(y_m), float(info.grid.total_width_m), float(y_m), b_mm=bw_mm)
            bx0, by0, bx1, by1 = [round(v * 1000.0, 1) for v in pl_b["bbox_2d"]]
            msp.add_line((bx0, by0), (bx1, by0), dxfattribs={"layer": "CONCRETE"})
            msp.add_line((bx0, by1), (bx1, by1), dxfattribs={"layer": "CONCRETE"})
        for x_m in info.grid.x_coords_m:
            pl_b = resolve_beam_placement(info, float(x_m), 0.0, float(x_m), float(info.grid.total_length_m), b_mm=bw_mm)
            bx0, by0, bx1, by1 = [round(v * 1000.0, 1) for v in pl_b["bbox_2d"]]
            msp.add_line((bx0, by0), (bx0, by1), dxfattribs={"layer": "CONCRETE"})
            msp.add_line((bx1, by0), (bx1, by1), dxfattribs={"layer": "CONCRETE"})

    # 3. Ban công 4 phía (Trước / Sau / Trái / Phải)
    if max_fc_mm > 10.0:
        _add_rect(msp, 0.0, -max_fc_mm, max_x, 0.0, "CONCRETE")
        _add_label(msp, f"BAN CONG TRUOC ({int(round(max_fc_mm))})", max_x / 2.0, -max_fc_mm / 2.0, height=140.0)
    if max_rc_mm > 10.0:
        _add_rect(msp, 0.0, max_y, max_x, max_y + max_rc_mm, "CONCRETE")
        _add_label(msp, f"BAN CONG SAU ({int(round(max_rc_mm))})", max_x / 2.0, max_y + max_rc_mm / 2.0, height=140.0)
    if max_lc_mm > 10.0:
        _add_rect(msp, -max_lc_mm, 0.0, 0.0, max_y, "CONCRETE")
        _add_label(msp, f"BAN CONG TRAI ({int(round(max_lc_mm))})", -max_lc_mm / 2.0, max_y / 2.0, height=125.0, rotation=90.0)
    if max_rrc_mm > 10.0:
        _add_rect(msp, max_x, 0.0, max_x + max_rrc_mm, max_y, "CONCRETE")
        _add_label(msp, f"BAN CONG PHAI ({int(round(max_rrc_mm))})", max_x + max_rrc_mm / 2.0, max_y / 2.0, height=125.0, rotation=90.0)

    # 4. Dầm phụ DP điển hình
    dp_story = next((s for s in info.stories if any(b.is_secondary and b.active for b in s.beams)), None)
    if dp_story is not None:
        for bm in dp_story.beams:
            if not bm.is_secondary or not bm.active:
                continue
            x1, y1 = bm.x1_m * 1000.0, bm.y1_m * 1000.0
            x2, y2 = bm.x2_m * 1000.0, bm.y2_m * 1000.0
            msp.add_line((x1, y1), (x2, y2), dxfattribs={"layer": "SEC_BEAM"})
            _add_label(msp, f"{bm.label} ({bm.b_mm}x{bm.h_mm})", 0.5 * (x1 + x2), 0.5 * (y1 + y2) + 220.0, height=120.0, layer="SEC_BEAM")

    # 5. Ô Cầu thang bộ trên mặt bằng
    sw = info.stairwell
    if sw.enabled and info.stories:
        sw_s_idx = max(0, min(int(sw.start_story_index), len(info.stories) - 1))
        sw_rect = info.get_stairwell_rect_in_bay(sw_s_idx, sw.bay_ix, sw.bay_iy)
        if sw_rect is not None:
            _draw_stairwell_dxf(
                msp,
                sw_rect[0] * 1000.0,
                sw_rect[1] * 1000.0,
                sw_rect[2] * 1000.0,
                sw_rect[3] * 1000.0,
                sw.span_direction,
                int(sw.waist_mm),
                getattr(sw, "stair_type_code", "2_ve_chu_U"),
            )

    # 5A1. Lỗ mở giếng trời / thông tầng bán phần (slab_openings tầng điển hình)
    _op_story = next((s for s in info.stories if getattr(s, "slab_openings", None)), None)
    if _op_story is not None:
        for _op in getattr(_op_story, "slab_openings", None) or []:
            _ox0 = float(_op.get("x0_m", 0.0) if isinstance(_op, dict) else getattr(_op, "x0_m", 0.0)) * 1000.0
            _oy0 = float(_op.get("y0_m", 0.0) if isinstance(_op, dict) else getattr(_op, "y0_m", 0.0)) * 1000.0
            _ox1 = float(_op.get("x1_m", 0.0) if isinstance(_op, dict) else getattr(_op, "x1_m", 0.0)) * 1000.0
            _oy1 = float(_op.get("y1_m", 0.0) if isinstance(_op, dict) else getattr(_op, "y1_m", 0.0)) * 1000.0
            if _ox1 > _ox0 + 50.0 and _oy1 > _oy0 + 50.0:
                _add_rect(msp, _ox0, _oy0, _ox1, _oy1, "STAIR")
                msp.add_line((_ox0, _oy0), (_ox1, _oy1), dxfattribs={"layer": "STAIR"})
                msp.add_line((_ox0, _oy1), (_ox1, _oy0), dxfattribs={"layer": "STAIR"})
                _olbl = str((_op.get("label", "GIENG TROI") if isinstance(_op, dict) else getattr(_op, "label", "GIENG TROI")) or "GIENG TROI")
                _add_label(msp, _olbl, 0.5 * (_ox0 + _ox1), 0.5 * (_oy0 + _oy1), height=95.0, layer="STAIR")

    # 5A2. Chu vi Tường chắn đất Bán hầm / Tầng hầm — mép ngoài nằm gọn biên lưới trục [0..W]×[0..L], dày tw ăn vào trong
    if getattr(info, "basement", None) is not None and info.basement.enabled:
        tw_dxf = max(200.0, float(getattr(info.basement, "wall_thick_mm", 250) or 250))
        _add_rect(msp, 0.0, 0.0, max_x, max_y, "FOUND")
        if max_x > 2.0 * tw_dxf and max_y > 2.0 * tw_dxf:
            _add_rect(msp, tw_dxf, tw_dxf, max_x - tw_dxf, max_y - tw_dxf, "FOUND")
        _add_label(
            msp,
            f"VACH CHAN DAT HAM D={int(tw_dxf)}MM (CHON -{info.basement.buried_depth_m:.2f}M / DAY {info.basement.bottom_slab_mm}MM)",
            0.5 * max_x,
            -240.0 if max_fc_mm <= 10.0 else (-max_fc_mm - 260.0),
            height=115.0,
            layer="TITLE",
        )

    # 5B. Giếng Thang máy gia đình (nếu bật ở Bước 1)
    if getattr(info, "elevator", None) is not None and info.elevator.enabled and info.stories:
        ev_r = info.get_elevator_rect_in_bay(0)
        if ev_r is not None:
            ex0, ey0, ex1, ey1 = [v * 1000.0 for v in ev_r]
            _is_ev_wall = str(getattr(info.elevator, "shaft_type", "") or "") == "vach_btct"
            if _is_ev_wall:
                _ev_wt = max(180.0, float(getattr(info.elevator, "wall_thick_mm", getattr(info.elevator, "pit_wall_mm", 200)) or 200))
                _add_rect(msp, ex0 - _ev_wt, ey0 - _ev_wt, ex1 + _ev_wt, ey1 + _ev_wt, "CONCRETE")
            _add_rect(msp, ex0, ey0, ex1, ey1, "STAIR")
            msp.add_line((ex0, ey0), (ex1, ey1), dxfattribs={"layer": "STAIR"})
            msp.add_line((ex0, ey1), (ex1, ey0), dxfattribs={"layer": "STAIR"})
            _add_label(msp, f"THANG MAY {info.elevator.capacity_kg}KG", 0.5 * (ex0 + ex1), 0.5 * (ey0 + ey1) + 140.0, height=115.0, layer="TITLE")
            _add_label(msp, f"HO PIT -{info.elevator.pit_depth_m:.2f}M", 0.5 * (ex0 + ex1), 0.5 * (ey0 + ey1) - 40.0, height=95.0, layer="STAIR")
            if _is_ev_wall:
                _add_label(msp, f"LOI VACH BTCT D={int(_ev_wt)}MM", 0.5 * (ex0 + ex1), ey0 - _ev_wt - 140.0, height=95.0, layer="CONCRETE")

    # 6. Cột tại các giao trục hoạt động ở Tầng 1 (story_index=0, đúng tọa độ lệch biên SSOT)
    t1_story = info.stories[0] if info.stories else None
    for x, xl in zip(x_coords, info.grid.x_labels):
        for y, yl in zip(y_coords, info.grid.y_labels):
            ax = make_column_axis_id(xl, yl)
            if hasattr(info, "is_column_active") and not info.is_column_active(ax, story_index=0):
                continue
            if t1_story is not None and t1_story.column_sections:
                cb, ch = info.get_column_section_mm(t1_story, ax)
            else:
                cb, ch = col_b_mm, col_h_mm
            pl_c = resolve_column_placement(info, ax, int(cb), int(ch), use_eccentric=True, story_index=0)
            _add_rect(
                msp,
                round(pl_c["x0_m"] * 1000.0, 1),
                round(pl_c["y0_m"] * 1000.0, 1),
                round(pl_c["x1_m"] * 1000.0, 1),
                round(pl_c["y1_m"] * 1000.0, 1),
                "REBAR",
            )

    # 7. Chuỗi đường kích thước CAD 2 lớp (từng nhịp + tổng)
    y_dim1 = y_min_struct - 750.0
    y_dim2 = y_min_struct - 1300.0
    for i in range(len(info.grid.x_spans_m)):
        _add_dim_h(msp, x_coords[i], x_coords[i + 1], y_dim1, y_min_struct - 150.0)
    if len(info.grid.x_spans_m) > 1:
        _add_dim_h(msp, 0.0, max_x, y_dim2, y_dim1)

    x_dim1 = x_max_struct + 750.0
    x_dim2 = x_max_struct + 1300.0
    for j in range(len(info.grid.y_spans_m)):
        _add_dim_v(msp, y_coords[j], y_coords[j + 1], x_dim1, x_max_struct + 150.0)
    if len(info.grid.y_spans_m) > 1:
        _add_dim_v(msp, 0.0, max_y, x_dim2, x_dim1)

    _add_label(
        msp,
        f"1. MAT BANG LUOI TRUC & KET CAU ({info.grid.total_width_m}m x {info.grid.total_length_m}m)",
        max_x / 2.0,
        y_min_struct - ext - 650.0,
        height=240.0,
        layer="TITLE",
    )
    return x_max_struct + ext + 2600.0, y_min_struct - ext - 1100.0, y_max_struct + ext + 900.0


# Facade re-export giữ tương thích 100% đường dẫn import cũ
from exporters.dxf_element_drawings import (  # noqa: F401
    _draw_beam_elevation_dxf,
    _draw_beam_section_dxf,
    _draw_column_elevation_and_section_dxf,
    _draw_stair_section_dxf,
    _draw_foundation_plan_and_section_dxf,
    _draw_bbs_summary_table_dxf,
)
