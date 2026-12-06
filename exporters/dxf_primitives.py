"""Primitives vẽ CAD AutoCAD (.dxf): Layer, Dim 45°, Mặt bằng lưới trục, Dầm, Cột, Thang, Móng & Bảng BBS."""

import logging
import math
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

import ezdxf
from ezdxf.enums import TextEntityAlignment

from config.boq_norms import MIN_CONCRETE_COVER_MM
from core.design.rebar_user_check import parse_stirrup_label
from core.rebar_bbs_cutting import optimize_rebar_cutting
from core.rebar_bbs_generator import generate_project_bbs_items
from models.project_model import ProjectInfo, make_column_axis_id
from models.result_model import ProjectResults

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


def _draw_beam_elevation_dxf(
    msp,
    ox: float,
    oy: float,
    line_spans: List[Dict[str, Any]],
    title: str,
) -> float:
    """
    Vẽ Mặt cắt dọc Dầm liên tục nhiều nhịp (hoặc Dầm đơn 1 nhịp) đúng tỷ lệ mm:
    - Cột đỡ tại các trục, thân dầm, thép chạy suốt trên/dưới neo mỏ 90° ở 2 cột biên.
    - Thép tăng cường gối giữa chạy thẳng xuyên cột sang 2 bên (L_k/3 + b_cột + L_{k+1}/3).
    - Thép tăng cường nhịp dưới (0.75L), vùng rải đai L/4 - L/2 và đường kích thước nhịp.
    Trả về tọa độ X mép phải của bản vẽ mặt cắt dọc.
    """
    if not line_spans:
        return ox
    n_sp = len(line_spans)
    cw = 300.0
    spans_mm = [max(1200.0, round(float(sp.get("span_m", 4.0) or 4.0) * 1000.0)) for sp in line_spans]
    max_h = max(int(sp.get("h_mm", 400)) for sp in line_spans)
    h_scale = 2.2  # Phóng đứng 2.2x để tách bạch rõ 2 lớp thép khi xem ở tỷ lệ tổng thể
    y_top = oy + max_h * h_scale

    col_x0, col_x1, sp_x0, sp_x1 = [], [], [], []
    cur = ox
    for k in range(n_sp):
        col_x0.append(cur)
        col_x1.append(cur + cw)
        sp_x0.append(cur + cw)
        sp_x1.append(cur + cw + spans_mm[k])
        cur += cw + spans_mm[k]
    col_x0.append(cur)
    col_x1.append(cur + cw)
    x_end = cur + cw

    # Cột đỡ tại N+1 trục
    sup_names = [str(line_spans[0].get("left_support_name", "G1"))] + [
        str(sp.get("right_support_name", f"G{idx + 2}")) for idx, sp in enumerate(line_spans)
    ]
    for ci in range(n_sp + 1):
        _add_rect(msp, col_x0[ci], oy - 650.0, col_x1[ci], y_top + 650.0, "CONCRETE")
        _add_label(msp, sup_names[ci], 0.5 * (col_x0[ci] + col_x1[ci]), y_top + 900.0, height=150.0, layer="TITLE")

    y_t1 = y_top - 95.0
    y_t2 = y_top - 220.0
    cov_x = 65.0

    # Thân dầm, cốt đai & thép tăng cường nhịp
    for k, sp in enumerate(line_spans):
        hk = int(sp.get("h_mm", max_h)) * h_scale
        yb = y_top - hk
        y_b1 = yb + 95.0
        y_b2 = yb + 220.0
        _add_rect(msp, sp_x0[k], yb, sp_x1[k], y_top, "CONCRETE")

        # Vẽ đai tượng trưng vùng gối L/4 (dày) và giữa nhịp L/2 (thưa)
        sd, s_sup, s_mid = parse_stirrup_label(sp.get("shear", {}).get("label", ""), 8, 100, 200)
        l4 = spans_mm[k] / 4.0
        xc = sp_x0[k] + 80.0
        while xc <= sp_x0[k] + l4:
            msp.add_line((xc, y_b1), (xc, y_t1), dxfattribs={"layer": "STIRRUP"})
            xc += max(120.0, float(s_sup))
        xc = sp_x0[k] + l4 + max(220.0, float(s_mid))
        while xc < sp_x1[k] - l4:
            msp.add_line((xc, y_b1), (xc, y_t1), dxfattribs={"layer": "STIRRUP"})
            xc += max(220.0, float(s_mid))
        xc = sp_x1[k] - l4
        while xc <= sp_x1[k] - 60.0:
            msp.add_line((xc, y_b1), (xc, y_t1), dxfattribs={"layer": "STIRRUP"})
            xc += max(120.0, float(s_sup))

        # Thép dưới tăng cường giữa nhịp 0.75L
        bm = sp.get("bot_mid", {})
        bm_ac, bm_ad = int(bm.get("add_count", 0)), int(bm.get("add_diam_mm", 0))
        if bm_ac > 0 and bm_ad > 0:
            msp.add_line((sp_x0[k] + 0.125 * spans_mm[k], y_b2), (sp_x1[k] - 0.125 * spans_mm[k], y_b2), dxfattribs={"layer": "REBAR_EXTRA"})
            _add_label(msp, f"+{bm_ac}D{bm_ad} (0.75L)", 0.5 * (sp_x0[k] + sp_x1[k]), yb - 180.0, height=115.0, layer="REBAR_EXTRA")

        # Đường dim nhịp & nhãn nhịp + bước đai
        _add_dim_h(msp, sp_x0[k], sp_x1[k], oy - 950.0, oy - 400.0, tick=75.0, txt_h=130.0)
        _add_label(
            msp,
            f"{sp['beam_id']} ({sp['b_mm']}x{sp['h_mm']}) Dai D{sd}a{s_sup}/{s_mid}",
            0.5 * (sp_x0[k] + sp_x1[k]),
            oy - 1350.0,
            height=115.0,
        )

    # Thép trên & dưới chạy suốt toàn tuyến (bẻ mỏ 90° ở 2 cột biên)
    t_mc = int(line_spans[0]["top_left"].get("main_count", 2))
    t_md = int(line_spans[0]["top_left"].get("main_diam_mm", 16))
    b_mc = int(line_spans[0]["bot_mid"].get("main_count", 2))
    b_md = int(line_spans[0]["bot_mid"].get("main_diam_mm", 16))
    y_b_main = oy + 95.0

    msp.add_lwpolyline(
        [(col_x0[0] + cov_x, y_t1 - 300.0), (col_x0[0] + cov_x, y_t1), (col_x1[n_sp] - cov_x, y_t1), (col_x1[n_sp] - cov_x, y_t1 - 300.0)],
        dxfattribs={"layer": "REBAR"},
    )
    msp.add_lwpolyline(
        [(col_x0[0] + cov_x, y_b_main + 280.0), (col_x0[0] + cov_x, y_b_main), (col_x1[n_sp] - cov_x, y_b_main), (col_x1[n_sp] - cov_x, y_b_main + 280.0)],
        dxfattribs={"layer": "REBAR"},
    )

    # Tăng cường gối biên trái
    tl0 = line_spans[0]["top_left"]
    if int(tl0.get("add_count", 0)) > 0 and int(tl0.get("add_diam_mm", 0)) > 0:
        ac, ad = int(tl0["add_count"]), int(tl0["add_diam_mm"])
        cut_l = spans_mm[0] / 3.0
        msp.add_lwpolyline(
            [(col_x0[0] + cov_x * 1.8, y_t2 - 220.0), (col_x0[0] + cov_x * 1.8, y_t2), (sp_x0[0] + cut_l, y_t2)],
            dxfattribs={"layer": "REBAR_EXTRA"},
        )
        _add_label(msp, f"+{ac}D{ad} (L/3)", sp_x0[0] + cut_l * 0.5, y_top + 240.0, height=115.0, layer="REBAR_EXTRA")

    # Tăng cường các GỐI GIỮA (chạy thẳng xuyên cột sang 2 bên!)
    for k in range(1, n_sp):
        z_sup = line_spans[k]["top_left"]
        ac, ad = int(z_sup.get("add_count", 0)), int(z_sup.get("add_diam_mm", 0))
        if ac > 0 and ad > 0:
            cut_l = spans_mm[k - 1] / 3.0
            cut_r = spans_mm[k] / 3.0
            msp.add_line((sp_x1[k - 1] - cut_l, y_t2), (sp_x0[k] + cut_r, y_t2), dxfattribs={"layer": "REBAR_EXTRA"})
            _add_label(
                msp,
                f"GOI GIUA +{ac}D{ad} (L/3+L/3)",
                0.5 * (col_x0[k] + col_x1[k]),
                y_top + 320.0,
                height=115.0,
                layer="REBAR_EXTRA",
            )

    # Tăng cường gối biên phải
    trn = line_spans[-1]["top_right"]
    if int(trn.get("add_count", 0)) > 0 and int(trn.get("add_diam_mm", 0)) > 0:
        ac, ad = int(trn["add_count"]), int(trn["add_diam_mm"])
        cut_r = spans_mm[-1] / 3.0
        msp.add_lwpolyline(
            [(sp_x1[-1] - cut_r, y_t2), (col_x1[n_sp] - cov_x * 1.8, y_t2), (col_x1[n_sp] - cov_x * 1.8, y_t2 - 220.0)],
            dxfattribs={"layer": "REBAR_EXTRA"},
        )
        _add_label(msp, f"+{ac}D{ad} (L/3)", sp_x1[-1] - cut_r * 0.5, y_top + 240.0, height=115.0, layer="REBAR_EXTRA")

    # Đánh dấu 3 tuyến mặt cắt 1-1 (Gối trái), 2-2 (Giữa nhịp 1), 3-3 (Gối giữa / Gối phải)
    sec_marks = [
        (sp_x0[0] + min(350.0, 0.10 * spans_mm[0]), "1-1"),
        (0.5 * (sp_x0[0] + sp_x1[0]), "2-2"),
        ((sp_x1[0] - min(350.0, 0.10 * spans_mm[0])) if n_sp >= 2 else (sp_x1[-1] - min(350.0, 0.10 * spans_mm[-1])), "3-3"),
    ]
    for sx_m, sm_lbl in sec_marks:
        msp.add_line((sx_m, oy - 360.0), (sx_m, y_top + 460.0), dxfattribs={"layer": "CALLOUT"})
        _add_label(msp, sm_lbl, sx_m, y_top + 590.0, height=110.0, layer="CALLOUT")
        _add_label(msp, sm_lbl, sx_m, oy - 480.0, height=110.0, layer="CALLOUT")

    # Đường dim tổng tuyến dầm & ghi chú neo lan >= 35d
    if n_sp >= 2:
        _add_dim_h(msp, col_x0[0], col_x1[n_sp], oy - 1650.0, oy - 950.0, tick=75.0, txt_h=130.0)
    _add_label(
        msp,
        f"{title} | CHAY SUOT TREN {t_mc}D{t_md} - DUOI {b_mc}D{b_md} | NEO lan>=35d",
        0.5 * (ox + x_end),
        oy - 2050.0,
        height=175.0,
        layer="TITLE",
    )
    return x_end


def _draw_beam_section_dxf(
    msp,
    ox: float,
    oy: float,
    title: str,
    b_mm: int,
    h_mm: int,
    top_n: int,
    top_d: int,
    top_add_n: int,
    top_add_d: int,
    bot_n: int,
    bot_d: int,
    bot_add_n: int,
    bot_add_d: int,
    stirrup_label: str,
    scale: float = 3.0,
) -> None:
    """Vẽ mặt cắt ngang dầm chuẩn TCVN 5574:2018 (ưu tiên chung Hàng 1, tách Hàng 2 thẳng trục sát đai)."""
    cover = MIN_CONCRETE_COVER_MM["beam"]
    d_st = 8.0
    avail_w = b_mm - 2.0 * (cover + d_st)
    bw, bh = b_mm * scale, h_mm * scale
    _add_rect(msp, ox, oy, ox + bw, oy + bh, "CONCRETE")

    s_off = (cover + d_st / 2.0) * scale
    _add_rect(msp, ox + s_off, oy + s_off, ox + bw - s_off, oy + bh - s_off, "STIRRUP")

    def place_zone(n_m: int, d_m: int, n_a: int, d_a: int, is_top: bool) -> None:
        if n_m <= 0 or d_m <= 0:
            n_m, d_m = 2, 14
        margin_m = cover + d_st + d_m / 2.0
        xs_m = [b_mm / 2.0] if n_m == 1 else [margin_m + i * (b_mm - 2.0 * margin_m) / (n_m - 1) for i in range(n_m)]
        y1 = (h_mm - (cover + d_st + d_m / 2.0)) if is_top else (cover + d_st + d_m / 2.0)

        if n_a <= 0 or d_a <= 0:
            min_cl0 = max(30.0, float(d_m)) if is_top else max(25.0, float(d_m))
            cl0 = (avail_w - n_m * d_m) / max(n_m - 1, 1)
            if cl0 >= min_cl0 - 0.5 or n_m <= 2:
                for xm in xs_m:
                    msp.add_circle((ox + xm * scale, oy + y1 * scale), (d_m / 2.0) * scale, dxfattribs={"layer": "REBAR"})
                return
            # Tự tách sang 2 lớp đối xứng nếu xếp 1 lớp bị kẹt đá (TCVN 5574 §10.3.1)
            n1_s = max(2, int(math.ceil(n_m / 2.0)))
            n2_s = max(0, n_m - n1_s)
            xs_1 = [margin_m + i * (b_mm - 2.0 * margin_m) / max(1, n1_s - 1) for i in range(n1_s)]
            for xm in xs_1:
                msp.add_circle((ox + xm * scale, oy + y1 * scale), (d_m / 2.0) * scale, dxfattribs={"layer": "REBAR"})
            if n2_s > 0:
                dy_s = float(d_m) + min_cl0
                y2_s = (y1 - dy_s) if is_top else (y1 + dy_s)
                xs_2 = [xs_1[0], xs_1[-1]] if n2_s == 2 else xs_1[:n2_s]
                for xa in xs_2:
                    msp.add_circle((ox + xa * scale, oy + y2_s * scale), (d_m / 2.0) * scale, dxfattribs={"layer": "REBAR_EXTRA"})
            return

        d_max = max(d_m, d_a)
        min_clear = max(30.0, float(d_max)) if is_top else max(25.0, float(d_max))
        clear_x = (avail_w - (n_m * d_m + n_a * d_a)) / max(n_m + n_a - 1, 1)

        if clear_x >= min_clear and n_m == 2:
            diams = [d_m] + [d_a] * n_a + [d_m]
            cur_x = cover + d_st
            for idx_d, d_cur in enumerate(diams):
                cx = cur_x + d_cur / 2.0
                yc = (h_mm - (cover + d_st + d_cur / 2.0)) if is_top else (cover + d_st + d_cur / 2.0)
                ly = "REBAR" if idx_d in (0, len(diams) - 1) else "REBAR_EXTRA"
                msp.add_circle((ox + cx * scale, oy + yc * scale), (d_cur / 2.0) * scale, dxfattribs={"layer": ly})
                cur_x += d_cur + clear_x
        else:
            for xm in xs_m:
                msp.add_circle((ox + xm * scale, oy + y1 * scale), (d_m / 2.0) * scale, dxfattribs={"layer": "REBAR"})
            dy = d_m / 2.0 + d_a / 2.0 + min_clear
            y2 = (y1 - dy) if is_top else (y1 + dy)
            xs_a = [xs_m[0], xs_m[-1]] if n_a == 2 else xs_m[:n_a]
            for xa in xs_a:
                msp.add_circle((ox + xa * scale, oy + y2 * scale), (d_a / 2.0) * scale, dxfattribs={"layer": "REBAR_EXTRA"})

    place_zone(top_n, top_d, top_add_n, top_add_d, True)
    place_zone(bot_n, bot_d, bot_add_n, bot_add_d, False)

    # Móc đai 135° chuẩn kháng chấn & thép giá hông khi h >= 700mm (TCVN 5574:2018)
    hk_d = 35.0 * scale
    msp.add_line((ox + bw - s_off, oy + bh - s_off), (ox + bw - s_off - hk_d, oy + bh - s_off - hk_d), dxfattribs={"layer": "STIRRUP"})
    if h_mm >= 700:
        xm_s = (cover + d_st + 6.0) * scale
        msp.add_circle((ox + xm_s, oy + bh * 0.5), 6.0 * scale, dxfattribs={"layer": "REBAR_EXTRA"})
        msp.add_circle((ox + bw - xm_s, oy + bh * 0.5), 6.0 * scale, dxfattribs={"layer": "REBAR_EXTRA"})

    # Đường kích thước b x h chuẩn CAD gạch chéo 45° (hiển thị đúng giá trị thật b_mm, h_mm không bị nhân scale)
    _add_dim_h(msp, ox, ox + bw, oy - 140.0, oy - 20.0, tick=32.0, txt_h=85.0, value_override=str(int(b_mm)))
    _add_dim_v(msp, oy, oy + bh, ox - 160.0, ox - 20.0, tick=32.0, txt_h=85.0, value_override=str(int(h_mm)))
    _add_bar_callout_dxf(msp, ox + bw - s_off, oy + bh * 0.5, ox + bw + 260.0, oy + bh * 0.5, "5", f"Dai {stirrup_label}", r=65.0)

    _add_label(msp, title, ox + bw / 2.0, oy - 340.0, height=125.0, layer="TITLE")
    _add_label(msp, f"{b_mm}x{h_mm} | Dai {stirrup_label}", ox + bw / 2.0, oy - 420.0, height=100.0)
    top_str = f"Tren: {top_n}D{top_d}" + (f"+{top_add_n}D{top_add_d}" if top_add_n > 0 else "")
    bot_str = f"Duoi: {bot_n}D{bot_d}" + (f"+{bot_add_n}D{bot_add_d}" if bot_add_n > 0 else "")
    _add_label(msp, top_str, ox + bw / 2.0, oy + bh + 180.0, height=95.0)
    _add_label(msp, bot_str, ox + bw / 2.0, oy - 600.0, height=95.0)


def _draw_column_elevation_and_section_dxf(
    msp,
    ox: float,
    oy: float,
    col: dict,
    scale: float = 3.0,
) -> None:
    """Vẽ Mặt cắt ngang Cột + Mặt cắt đứng chi tiết bố trí đai dày H/6 & vùng nối chồng."""
    b_mm = int(col.get("b_mm", 220))
    h_mm = int(col.get("h_mm", 300))
    n_bars = int(col.get("rebar_count", 4)) or 4
    d_bar = int(col.get("rebar_diam_mm", 16)) or 16
    H_mm = float(col.get("height_m", 3.4) or 3.4) * 1000.0
    stirrup_label = _cad_text(str(col.get("stirrup_label", "D8a100/200")))
    cid = str(col.get("col_id", "C1"))

    # 1. Mặt cắt ngang cột
    cover = MIN_CONCRETE_COVER_MM["column"]
    d_st = 8.0
    cw, ch = h_mm * scale, b_mm * scale
    _add_rect(msp, ox, oy, ox + cw, oy + ch, "CONCRETE")
    s_off = (cover + d_st / 2.0) * scale
    _add_rect(msp, ox + s_off, oy + s_off, ox + cw - s_off, oy + ch - s_off, "STIRRUP")

    m_off = cover + d_st + max(d_bar, 14) / 2.0
    coords = [(m_off, m_off), (h_mm - m_off, m_off), (m_off, b_mm - m_off), (h_mm - m_off, b_mm - m_off)]
    rem_bars = max(0, n_bars - 4)
    n_h_mid, n_b_mid = 0, 0
    while rem_bars >= 2:
        if n_h_mid <= n_b_mid + (1 if h_mm >= 1.2 * b_mm else 0):
            n_h_mid += 1
        else:
            n_b_mid += 1
        rem_bars -= 2
    if n_h_mid > 0:
        for i in range(1, n_h_mid + 1):
            xv = m_off + i * (h_mm - 2.0 * m_off) / (n_h_mid + 1)
            coords.extend([(xv, m_off), (xv, b_mm - m_off)])
    if n_b_mid > 0:
        for i in range(1, n_b_mid + 1):
            yv = m_off + i * (b_mm - 2.0 * m_off) / (n_b_mid + 1)
            coords.extend([(m_off, yv), (h_mm - m_off, yv)])

    # Móc đai 135° & đai nhánh phụ cho thanh trung gian (TCVN 5574:2018 §10.3.4)
    hk_c = 34.0 * scale
    msp.add_line((ox + cw - s_off, oy + ch - s_off), (ox + cw - s_off - hk_c, oy + ch - s_off - hk_c), dxfattribs={"layer": "STIRRUP"})
    if n_h_mid > 0:
        for i in range(1, n_h_mid + 1):
            xv = m_off + i * (h_mm - 2.0 * m_off) / (n_h_mid + 1)
            msp.add_line((ox + xv * scale, oy + m_off * scale), (ox + xv * scale, oy + (b_mm - m_off) * scale), dxfattribs={"layer": "STIRRUP"})
    if n_b_mid > 0:
        for i in range(1, n_b_mid + 1):
            yv = m_off + i * (b_mm - 2.0 * m_off) / (n_b_mid + 1)
            msp.add_line((ox + m_off * scale, oy + yv * scale), (ox + (h_mm - m_off) * scale, oy + yv * scale), dxfattribs={"layer": "STIRRUP"})

    for cx, cy in coords:
        msp.add_circle((ox + cx * scale, oy + cy * scale), (d_bar / 2.0) * scale, dxfattribs={"layer": "REBAR"})

    _add_dim_h(msp, ox, ox + cw, oy - 140.0, oy - 20.0, tick=32.0, txt_h=85.0, value_override=str(int(h_mm)))
    _add_dim_v(msp, oy, oy + ch, ox - 160.0, ox - 20.0, tick=32.0, txt_h=85.0, value_override=str(int(b_mm)))
    _add_label(msp, f"MAT CAT COT {cid}", ox + cw / 2.0, oy - 320.0, height=125.0, layer="TITLE")
    _add_label(msp, f"{b_mm}x{h_mm} | {n_bars}D{d_bar} | Dai {stirrup_label}", ox + cw / 2.0, oy - 420.0, height=95.0)

    # 2. Mặt cắt dọc cột (tỷ lệ thu gọn cao = 2400mm để xếp gọn cùng cụm)
    ex = ox + cw + 900.0
    ey = oy - 200.0
    ew = max(420.0, h_mm * 1.8)
    eh = 2200.0
    _add_rect(msp, ex, ey, ex + ew, ey + eh, "CONCRETE")
    # 2 dải dầm tầng trên & dưới
    _add_rect(msp, ex - 250.0, ey - 280.0, ex + ew + 250.0, ey, "CONCRETE")
    _add_rect(msp, ex - 250.0, ey + eh, ex + ew + 250.0, ey + eh + 280.0, "CONCRETE")
    # Thép dọc chạy qua tầng
    msp.add_line((ex + 70.0, ey - 240.0), (ex + 70.0, ey + eh + 550.0), dxfattribs={"layer": "REBAR"})
    msp.add_line((ex + ew - 70.0, ey - 240.0), (ex + ew - 70.0, ey + eh + 550.0), dxfattribs={"layer": "REBAR"})
    # Rải đai dày H/6 2 đầu (hoặc suốt chiều cao a100 nếu là Cột ngắn chiếu nghỉ cầu thang)
    is_short_sc = bool(col.get("short_column_stair", False))
    z_dense = eh / 5.0
    yc = ey + 60.0
    while yc <= ey + eh - 50.0:
        msp.add_line((ex + 70.0, yc), (ex + ew - 70.0, yc), dxfattribs={"layer": "STIRRUP"})
        yc += 95.0 if (is_short_sc or yc < ey + z_dense or yc > ey + eh - z_dense) else 190.0

    _add_dim_v(msp, ey, ey + eh, ex + ew + 380.0, ex + ew + 60.0, tick=60.0, txt_h=115.0, value_override=str(int(round(H_mm))))
    _col_note_cad = (
        f"H={int(round(H_mm))}mm | COT NGAN CHIEU NGHI (DAI a100 SUOT THAN)"
        if is_short_sc
        else f"H={int(round(H_mm))}mm | NOI NGOAI NUT"
    )
    _add_label(msp, _col_note_cad, ex + ew / 2.0, ey - 480.0, height=105.0, layer="TITLE")


def _draw_stair_section_dxf(msp, ox: float, oy: float, stair: dict) -> None:
    """Vẽ Mặt cắt dọc Cầu thang bộ 2 vế (bản nghiêng + chiếu nghỉ + tách thép góc lõm TCVN 5574)."""
    run_mm = float(stair.get("flight_run_m", 2.4) or 2.4) * 1000.0
    land_mm = float(stair.get("landing_width_m", 1.1) or 1.1) * 1000.0
    rise_half = float(stair.get("story_height_m", 3.4) or 3.4) * 500.0
    hs = float(stair.get("waist_thickness_mm", 120) or 120) * 1.4
    dcn_w, dcn_h = 240.0, 380.0

    # Bản nghiêng + Chiếu nghỉ (đa giác kín)
    x_s, y_s = ox, oy
    x_m, y_m = ox + run_mm, oy + rise_half
    x_e = x_m + land_mm
    poly = [
        (x_s, y_s),
        (x_m, y_m),
        (x_e, y_m),
        (x_e, y_m + hs),
        (x_m - hs * 0.4, y_m + hs),
        (x_s, y_s + hs),
        (x_s, y_s),
    ]
    msp.add_lwpolyline(poly, dxfattribs={"layer": "CONCRETE"})
    # Dầm chiếu nghỉ
    _add_rect(msp, x_e - dcn_w, y_m - dcn_h, x_e, y_m, "CONCRETE")

    # Tách thép góc lõm (thép dưới bản nghiêng chạy thẳng neo lên chiếu nghỉ, KHÔNG bẻ cong bám góc lõm!)
    msp.add_line((x_s + 40.0, y_s + 38.0), (x_m + 360.0, y_m + hs - 38.0), dxfattribs={"layer": "REBAR"})
    msp.add_line((x_m - 260.0, y_m + 38.0), (x_e - 45.0, y_m + 38.0), dxfattribs={"layer": "REBAR"})
    # Thép mũ gối trên
    msp.add_lwpolyline([(x_e - 45.0, y_m + hs - 38.0), (x_m - 420.0, y_m + hs - 38.0)], dxfattribs={"layer": "REBAR_EXTRA"})

    _add_label(
        msp,
        f"MAT CAT DOC CAU THANG {stair.get('stair_id', 'CT1')} (TACH THEP GOC LOM)",
        0.5 * (x_s + x_e),
        oy - 320.0,
        height=135.0,
        layer="TITLE",
    )
    _add_label(
        msp,
        f"Ban duoi: {stair.get('main_bot_label', 'D10a150')} | Mu goi: {stair.get('top_sup_label', 'D10a150')} | hs={int(stair.get('waist_thickness_mm', 120))}mm",
        0.5 * (x_s + x_e),
        oy - 540.0,
        height=105.0,
    )


def _draw_foundation_plan_and_section_dxf(
    msp,
    ox: float,
    oy: float,
    found: dict,
    neck_h_mm: float = 1000.0,
    tie_beam_b_mm: int = 200,
    tie_beam_h_mm: int = 350,
    tie_beam_enabled: bool = True,
    is_basement: bool = False,
    plinth_label_cad: str = "GIANG MONG / DA KIENG",
) -> None:
    """Vẽ Mặt bằng + Mặt cắt đứng Móng điển hình đúng kích thước thật (mm)."""
    L_mm = float(found["L_m"]) * 1000.0
    B_mm = float(found["B_m"]) * 1000.0
    H_mm = float(found["H_m"]) * 1000.0
    is_pile = found.get("foundation_type") == "Móng cọc ép"

    # 1. Mặt bằng móng
    _add_rect(msp, ox, oy, ox + L_mm, oy + B_mm, "CONCRETE")
    cx, cy = ox + L_mm / 2.0, oy + B_mm / 2.0
    _add_rect(msp, cx - 150.0, cy - 110.0, cx + 150.0, cy + 110.0, "REBAR")

    if is_pile:
        n_p = int(found.get("pile_count", 2))
        d_mm = float(found.get("pile_section_mm", 250))
        s = 3.0 * d_mm
        if n_p <= 1:
            p_pts = [(0.0, 0.0)]
        elif n_p == 2:
            p_pts = [(-s / 2, 0.0), (s / 2, 0.0)]
        elif n_p == 3:
            h_tri = s * math.sqrt(3) / 2.0
            p_pts = [(-s / 2, -h_tri / 3), (s / 2, -h_tri / 3), (0.0, 2 * h_tri / 3)]
        elif n_p == 4:
            p_pts = [(-s / 2, -s / 2), (s / 2, -s / 2), (-s / 2, s / 2), (s / 2, s / 2)]
        elif n_p == 5:
            p_pts = [(-s / 2, -s / 2), (s / 2, -s / 2), (-s / 2, s / 2), (s / 2, s / 2), (0.0, 0.0)]
        elif n_p == 6:
            p_pts = [(gx, gy) for gx in (-s, 0.0, s) for gy in (-s / 2, s / 2)]
        elif n_p == 7:
            p_pts = [(gx, gy) for gx in (-s, 0.0, s) for gy in (-s, s)] + [(0.0, 0.0)]
        elif n_p == 8:
            p_pts = [(gx, gy) for gx in (-s, 0.0, s) for gy in (-s, 0.0, s) if not (gx == 0.0 and gy == 0.0)]
        else:
            p_pts = [(gx, gy) for gx in (-s, 0.0, s) for gy in (-s, 0.0, s)]
        for px, py in p_pts:
            _add_rect(msp, cx + px - d_mm / 2, cy + py - d_mm / 2, cx + px + d_mm / 2, cy + py + d_mm / 2, "STIRRUP")

    _add_dim_h(msp, ox, ox + L_mm, oy - 340.0, oy - 80.0, tick=65.0, txt_h=120.0)
    _add_dim_v(msp, oy, oy + B_mm, ox + L_mm + 340.0, ox + L_mm + 80.0, tick=65.0, txt_h=120.0)

    # 2. Mặt cắt đứng móng đặt ngay bên phải
    sx = ox + L_mm + 950.0
    sy = oy + 150.0
    _add_rect(msp, sx, sy, sx + L_mm, sy + H_mm, "CONCRETE")
    # Lớp bê tông lót 100mm
    _add_rect(msp, sx - 100.0, sy - 100.0, sx + L_mm + 100.0, sy, "DIM")
    # Cổ móng / Cổ cột đồng bộ theo chiều cao Cổ móng khai báo ở Bước 1
    draw_neck = max(550.0, min(2200.0, float(neck_h_mm or 1000.0)))
    scx = sx + L_mm / 2.0
    _add_rect(msp, scx - 150.0, sy + H_mm, scx + 150.0, sy + H_mm + draw_neck, "CONCRETE")
    _h_tag_dxf = "H_HAM" if is_basement else "H_CO"
    _add_label(msp, f"{_h_tag_dxf}={int(round(float(neck_h_mm or 1000.0)))}mm", scx + 210.0, sy + H_mm + draw_neck * 0.5, height=110.0, layer="DIM")
    # Đường cao độ cốt ±0.000 & đầu Giằng móng / Đà kiềng giao cổ cột
    y_gl = sy + H_mm + draw_neck
    msp.add_line((sx - 260.0, y_gl), (sx + L_mm + 260.0, y_gl), dxfattribs={"layer": "DIM"})
    _add_level_symbol_dxf(msp, sx - 160.0, y_gl, "+-0.000 (TANG 1)", size=130.0)
    _add_level_symbol_dxf(msp, sx - 160.0, sy, f"-{int(round(H_mm + float(neck_h_mm or 0.0))) / 1000.0:.3f}", size=120.0)
    if tie_beam_enabled:
        dk_h_d = min(draw_neck * 0.85, max(250.0, float(tie_beam_h_mm or 350)))
        _add_rect(msp, sx - 200.0, y_gl - dk_h_d, scx - 150.0, y_gl, "TIE_BEAM")
        _add_rect(msp, scx + 150.0, y_gl - dk_h_d, sx + L_mm + 200.0, y_gl, "TIE_BEAM")
        msp.add_line((sx - 180.0, y_gl - 45.0), (sx + L_mm + 180.0, y_gl - 45.0), dxfattribs={"layer": "REBAR_EXTRA"})
        msp.add_line((sx - 180.0, y_gl - dk_h_d + 45.0), (sx + L_mm + 180.0, y_gl - dk_h_d + 45.0), dxfattribs={"layer": "REBAR_EXTRA"})
        _add_label(
            msp,
            f"{_cad_text(plinth_label_cad)} {tie_beam_b_mm}x{tie_beam_h_mm} (COT +-0.000)",
            scx,
            y_gl + 170.0,
            height=95.0,
            layer="TIE_BEAM",
        )
    # Thép đáy móng (bẻ mỏ 2 đầu) & thép chờ cổ cột vượt lên trên cốt ±0.00
    msp.add_lwpolyline([(sx + 70.0, sy + 240.0), (sx + 70.0, sy + 75.0), (sx + L_mm - 70.0, sy + 75.0), (sx + L_mm - 70.0, sy + 240.0)], dxfattribs={"layer": "REBAR"})
    msp.add_lwpolyline([(scx - 110.0, y_gl + 320.0), (scx - 110.0, sy + 120.0), (scx - 350.0, sy + 120.0)], dxfattribs={"layer": "REBAR"})
    msp.add_lwpolyline([(scx + 110.0, y_gl + 320.0), (scx + 110.0, sy + 120.0), (scx + 350.0, sy + 120.0)], dxfattribs={"layer": "REBAR"})
    if is_pile:
        d_mm = float(found.get("pile_section_mm", 250))
        msp.add_lwpolyline(
            [(sx + 85.0, sy + 150.0), (sx + 85.0, sy + H_mm - 65.0), (sx + L_mm - 85.0, sy + H_mm - 65.0), (sx + L_mm - 85.0, sy + 150.0)],
            dxfattribs={"layer": "REBAR_EXTRA"},
        )
        for frac in (0.38, 0.66):
            yh_d = sy + H_mm * frac
            msp.add_line((sx + 75.0, yh_d), (sx + L_mm - 75.0, yh_d), dxfattribs={"layer": "STIRRUP"})
        for px_off in (-min(L_mm * 0.28, 375.0), min(L_mm * 0.28, 375.0)):
            _add_rect(msp, scx + px_off - d_mm / 2.0, sy - 650.0, scx + px_off + d_mm / 2.0, sy + 100.0, "STIRRUP")
            msp.add_lwpolyline([(scx + px_off - 70.0, sy - 220.0), (scx + px_off - 70.0, sy + 140.0), (scx + px_off - 160.0, sy + min(H_mm - 90.0, 480.0))], dxfattribs={"layer": "REBAR"})
            msp.add_lwpolyline([(scx + px_off + 70.0, sy - 220.0), (scx + px_off + 70.0, sy + 140.0), (scx + px_off + 160.0, sy + min(H_mm - 90.0, 480.0))], dxfattribs={"layer": "REBAR"})
        _add_label(
            msp,
            f"RO TREN: {found.get('top_rebar_x_label', 'D10a200')} | DAI HONG: {found.get('side_hoop_label', '2 LOP D10')}",
            scx,
            y_gl + 430.0,
            height=95.0,
            layer="REBAR_EXTRA",
        )

    _add_dim_v(msp, sy, sy + H_mm, sx + L_mm + 280.0, sx + L_mm + 60.0, tick=60.0, txt_h=115.0)
    _add_dim_v(msp, sy + H_mm, y_gl, sx + L_mm + 280.0, scx + 150.0, tick=60.0, txt_h=115.0)

    lbl = f"MONG DIEN HINH {found['foundation_id']} ({int(L_mm)}x{int(B_mm)}xH{int(H_mm)})"
    _add_label(msp, lbl, ox + L_mm / 2.0, oy - 680.0, height=140.0, layer="TITLE")
    _add_label(
        msp,
        f"Thep day X: {found['rebar_x_label']} | Y: {found['rebar_y_label']}",
        ox + L_mm / 2.0,
        oy - 900.0,
        height=105.0,
    )


def _draw_bbs_summary_table_dxf(
    msp,
    ox: float,
    oy: float,
    info: ProjectInfo,
    results: ProjectResults,
    boq_settings: Optional[Any] = None,
) -> float:
    """Vẽ Bảng Tổng hợp Cốt thép theo Đường kính (BBS & Cắt thép 11.7m) ngay trên bản vẽ CAD."""
    bbs_items = (
        generate_project_bbs_items(
            info, results,
            tie_beam_b_mm=int(boq_settings.tie_beam_b_mm),
            tie_beam_h_mm=int(boq_settings.tie_beam_h_mm),
            tie_beam_d_mm=int(boq_settings.tie_beam_rebar_diam_mm),
        )
        if boq_settings is not None
        else generate_project_bbs_items(info, results)
    )
    if not bbs_items:
        return oy
    cut_res = optimize_rebar_cutting(bbs_items)
    rows = cut_res.get("summary_rows", [])
    if not rows:
        return oy

    col_ws = [900.0, 1500.0, 1100.0, 1100.0, 1100.0, 950.0]
    tot_w = sum(col_ws)
    row_h = 340.0
    headers = ["DK", "QUY CACH", "SO CAY 11.7M", "KL TK (KG)", "KL MUA (KG)", "HAO HUT"]

    _add_label(
        msp,
        f"BANG TONG HOP COT THEP BBS & CAT THEP 11.7M ({len(bbs_items)} SO HIEU SH)",
        ox + tot_w / 2.0,
        oy + 220.0,
        height=160.0,
        layer="TITLE",
    )

    def _draw_row(y_top: float, vals: List[str], layer_txt: str = "TEXT") -> None:
        cur_x = ox
        for w_c, v in zip(col_ws, vals):
            _add_rect(msp, cur_x, y_top - row_h, cur_x + w_c, y_top, "TITLEBLOCK")
            _add_label(msp, v, cur_x + w_c / 2.0, y_top - row_h / 2.0, height=110.0, layer=layer_txt)
            cur_x += w_c

    cur_y = oy
    _draw_row(cur_y, headers, "TITLE")
    cur_y -= row_h
    for r in rows:
        _draw_row(
            cur_y,
            [
                str(r["Đường kính"]),
                str(r["Quy cách"]),
                str(r["Số cây 11.7m cần mua"]),
                f"{float(r['KL thiết kế (kg)']):,.1f}",
                f"{float(r['KL cần mua (kg)']):,.1f}",
                f"{float(r['Hao hụt tổng (%)']):.1f}%",
            ],
        )
        cur_y -= row_h

    tots = cut_res["totals"]
    _draw_row(
        cur_y,
        [
            "TONG",
            f"{len(bbs_items)} SH",
            "-",
            f"{float(tots['design_kg']):,.1f}",
            f"{float(tots['purchase_kg']):,.1f}",
            f"{float(tots['overall_waste_pct']):.1f}%",
        ],
        "TITLE",
    )
    return cur_y - row_h
