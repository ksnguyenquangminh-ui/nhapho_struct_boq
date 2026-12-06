"""Lõi tiêu chuẩn đồ họa AutoCAD (.dxf) thi công Việt Nam — Công ty TNHH Thiết kế và Thi công Xây dựng Nguyễn Gia.

Bao gồm:
- Hệ đơn vị milimét ($INSUNITS = 4), vẽ 1:1 trong Model Space.
- Font TrueType Unicode Tahoma (NG_TAHOMA, NG_TAHOMA_BOLD) giữ nguyên dấu tiếng Việt và ký hiệu Ø.
- 12 Layer chuẩn kết cấu + Lineweight in monochrome.ctb sắc nét (KC_DEFPOINTS No-plot).
- DimStyle kiến trúc–kết cấu Việt Nam (NG_DIM_1, NG_DIM_25, NG_DIM_50, NG_DIM_75, NG_DIM_100) dùng gạch chéo _ARCHTICK.
- 6 AutoCAD Block chuẩn: BLK_TRUC, BLK_CAODO, BLK_SOHIEU, BLK_CATNGANG, BLK_NETGAY, BLK_KHUNGTEN_A3_NG.
- Collision Engine chống đè cụm leader thép và chống đè số Dim ngắn (50, 100, 200 mm).
- A3SheetManager tự nâng tỷ lệ (1/50 -> 1/75 -> 1/100) và tự sinh Paper Space Layout khóa Viewport sẵn sàng Batch Plot.
"""

from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

import ezdxf
from ezdxf.enums import TextEntityAlignment

from models.project_model import ProjectInfo, resolve_effective_building_grade

logger = logging.getLogger(__name__)

# ==============================================================================
# 1. HẰNG SỐ KHỔ GIẤY A3 NGANG (MM) & CỠ CHỮ IN CHUẨN
# ==============================================================================
A3_WIDTH_MM: float = 420.0
A3_HEIGHT_MM: float = 297.0

# Khung viền trong khổ A3 (lề trái 10mm đóng gáy, 3 lề còn lại 5mm)
FRAME_L: float = 10.0
FRAME_R: float = 415.0
FRAME_B: float = 5.0
FRAME_T: float = 292.0

# Dải khung tên nằm ngang đáy tờ theo mẫu Nguyễn Gia (cao 30mm)
TB_HEIGHT_MM: float = 30.0
TB_TOP_Y: float = FRAME_B + TB_HEIGHT_MM  # 35.0 mm

# Vùng vẽ hữu ích trên giấy A3 (rộng 397mm x cao 249mm)
DRAW_AREA_L: float = 14.0
DRAW_AREA_R: float = 411.0
DRAW_AREA_B: float = 39.0
DRAW_AREA_T: float = 288.0
DRAW_AREA_W: float = DRAW_AREA_R - DRAW_AREA_L  # 397.0 mm
DRAW_AREA_H: float = DRAW_AREA_T - DRAW_AREA_B  # 249.0 mm

FONT_REGULAR_STYLE: str = "NG_TAHOMA"
FONT_BOLD_STYLE: str = "NG_TAHOMA_BOLD"

# Bảng cỡ chữ & ký hiệu in trên giấy A3 (đơn vị mm trên giấy, nhân tỷ lệ S khi vẽ Model Space)
PAPER_TEXT_MM: Dict[str, float] = {
    "dim": 2.0,
    "rebar_note": 2.0,
    "bar_mark": 1.9,
    "sub_note": 2.2,
    "elevation": 2.2,
    "title": 3.5,
    "sheet_banner": 4.0,
    "axis_diameter": 8.5,
    "bar_mark_diameter": 4.0,
}

# 12 Layer chuẩn + Lineweight (đơn vị 1/100 mm theo chuẩn DXF)
STANDARD_LAYERS: Tuple[Tuple[str, int, str, int, bool], ...] = (
    ("KC_THEP_CHU", 1, "CONTINUOUS", 35, True),
    ("KC_THEP_DAI", 2, "CONTINUOUS", 18, True),
    ("KC_NET_CAT", 7, "CONTINUOUS", 30, True),
    ("KC_NET_THAY", 4, "CONTINUOUS", 18, True),
    ("KC_COT_SOLID", 7, "CONTINUOUS", 18, True),
    ("KC_NET_DUT", 8, "DASHED2", 15, True),
    ("KC_TRUC", 8, "CENTER2", 9, True),
    ("KC_DIM", 3, "CONTINUOUS", 13, True),
    ("KC_TEXT", 7, "CONTINUOUS", 18, True),
    ("KC_HATCH", 9, "CONTINUOUS", 9, True),
    ("KC_KHUNGTEN", 7, "CONTINUOUS", 25, True),
    ("KC_DEFPOINTS", 8, "CONTINUOUS", 0, False),
)

STANDARD_BLOCK_NAMES: Tuple[str, ...] = (
    "BLK_TRUC",
    "BLK_CAODO",
    "BLK_SOHIEU",
    "BLK_CATNGANG",
    "BLK_NETGAY",
    "BLK_KHUNGTEN_A3_NG",
)

STANDARD_SCALES: Tuple[int, ...] = (1, 25, 50, 75, 100)

TCVN_6084_REBAR_GRADES: Dict[str, str] = {
    "CI": "CB240-T",
    "AI": "CB240-T",
    "A-I": "CB240-T",
    "CB240T": "CB240-T",
    "CB240-T": "CB240-T",
    "CB300T": "CB300-T",
    "CB300-T": "CB300-T",
    "CII": "CB300-V",
    "AII": "CB300-V",
    "A-II": "CB300-V",
    "CB300V": "CB300-V",
    "CB300-V": "CB300-V",
    "CIII": "CB400-V",
    "AIII": "CB400-V",
    "A-III": "CB400-V",
    "SD390": "CB400-V",
    "CB400": "CB400-V",
    "CB400V": "CB400-V",
    "CB400-V": "CB400-V",
    "CIV": "CB500-V",
    "SD490": "CB500-V",
    "CB500": "CB500-V",
    "CB500V": "CB500-V",
    "CB500-V": "CB500-V",
}

_STD_DIAM_PAT = r"(?:6|8|10|12|14|16|18|20|22|25|28|32)"
_RE_COUNT_D_DIAM = re.compile(rf"(\d+)\s*[dD]\s*({_STD_DIAM_PAT})(?!\d)")
_RE_D_DIAM_SPACE = re.compile(
    rf"(?<![A-Za-z0-9])[dD]\s*({_STD_DIAM_PAT})\s*[aA@]\s*(\d+)(?:\s*/\s*(\d+))?"
)
_RE_COUNT_PHI_DIAM = re.compile(rf"(\d+)\s*\u00d8\s*({_STD_DIAM_PAT})(?!\d)")
_RE_PHI_DIAM_SPACE = re.compile(
    rf"\u00d8\s*({_STD_DIAM_PAT})\s*[aA@]\s*(\d+)(?:\s*/\s*(\d+))?"
)
_RE_PHI_DIAM_BARE = re.compile(rf"\u00d8\s*({_STD_DIAM_PAT})(?!\d)")


def normalize_rebar_grade_tcvn(grade: Any, default: str = "CB400-V") -> str:
    """Chuẩn hóa ký hiệu mác thép theo TCVN 1651:2018 & TCVN 6084:2012 (CB240-T / CB400-V ...)."""
    raw = str(grade or default).strip().upper().replace(" ", "")
    return TCVN_6084_REBAR_GRADES.get(raw, raw or default)


def unicode_cad_text(text: Any) -> str:
    """Chuẩn hóa chuỗi Unicode cho AutoCAD (font Tahoma): giữ dấu tiếng Việt và dùng Ø (\u00d8)."""
    s = str(text if text is not None else "")
    s = (
        s.replace("%%c", "\u00d8")
        .replace("%%C", "\u00d8")
        .replace("\u00f8", "\u00d8")
        .replace("\u03a6", "\u00d8")
        .replace("\u03c6", "\u00d8")
        .replace("\u00a0", " ")
        .replace("\r\n", " ")
        .replace("\n", " ")
    )
    return " ".join(s.split())


def format_rebar_callout_tcvn(text: Any, use_dxf_diam_code: bool = False) -> str:
    """Chuẩn hóa cú pháp ghi chú cốt thép theo TCVN 6084:2012 (VD: 3Ø18, Ø8a100/200)."""
    s = unicode_cad_text(text)
    if not s:
        return ""
    s = _RE_COUNT_D_DIAM.sub(lambda m: f"{m.group(1)}\u00d8{m.group(2)}", s)
    s = _RE_D_DIAM_SPACE.sub(
        lambda m: f"\u00d8{m.group(1)}a{m.group(2)}" + (f"/{m.group(3)}" if m.group(3) else ""),
        s,
    )
    s = _RE_COUNT_PHI_DIAM.sub(lambda m: f"{m.group(1)}\u00d8{m.group(2)}", s)
    s = _RE_PHI_DIAM_SPACE.sub(
        lambda m: f"\u00d8{m.group(1)}a{m.group(2)}" + (f"/{m.group(3)}" if m.group(3) else ""),
        s,
    )
    s = _RE_PHI_DIAM_BARE.sub(lambda m: f"\u00d8{m.group(1)}", s)
    if use_dxf_diam_code:
        s = s.replace("\u00d8", "%%c")
    return s


def paper_h(kind: str, scale: float) -> float:
    """Quy đổi chiều cao chữ/ký hiệu trên giấy A3 (mm) sang tọa độ Model Space theo tỷ lệ S."""
    return float(PAPER_TEXT_MM.get(kind, 2.0)) * float(scale)


# ==============================================================================
# 2. KHỞI TẠO DOCUMENT, STYLES, LINETYPES, LAYERS & DIMSTYLES
# ==============================================================================
def setup_standard_styles(doc: Any) -> None:
    """Tạo 2 TextStyle chuẩn Tahoma Unicode (thường & đậm)."""
    if FONT_REGULAR_STYLE not in doc.styles:
        doc.styles.add(FONT_REGULAR_STYLE, font="tahoma.ttf")
    if FONT_BOLD_STYLE not in doc.styles:
        doc.styles.add(FONT_BOLD_STYLE, font="tahomabd.ttf")


def setup_standard_linetypes(doc: Any) -> None:
    """Bảo đảm có đủ kiểu nét CENTER2 và DASHED2 chuẩn bản vẽ kết cấu."""
    if "CENTER2" not in doc.linetypes:
        doc.linetypes.add("CENTER2", pattern=[1.0, 0.625, -0.125, 0.125, -0.125])
    if "DASHED2" not in doc.linetypes:
        doc.linetypes.add("DASHED2", pattern=[0.5, 0.3125, -0.1875])


def setup_standard_layers(doc: Any) -> None:
    """Thiết lập đủ 12 Layer kết cấu chuẩn + Lineweight + No-plot cho KC_DEFPOINTS."""
    setup_standard_linetypes(doc)
    for name, color, ltype, lw, is_plot in STANDARD_LAYERS:
        use_lt = ltype if ltype in doc.linetypes else "CONTINUOUS"
        if name not in doc.layers:
            ly = doc.layers.add(name, color=color, linetype=use_lt, lineweight=lw)
        else:
            ly = doc.layers.get(name)
            ly.dxf.color = color
            ly.dxf.linetype = use_lt
            ly.dxf.lineweight = lw
        ly.dxf.plot = 1 if is_plot else 0


def ensure_dimstyle(doc: Any, scale: int) -> str:
    """Khởi tạo (hoặc lấy) DimStyle NG_DIM_{scale} dùng gạch chéo _ARCHTICK & font NG_TAHOMA."""
    sc = max(1, int(scale))
    name = f"NG_DIM_{sc}"
    if name in doc.dimstyles:
        return name
    ds = doc.dimstyles.new(name)
    ds.dxf.dimtxsty = FONT_REGULAR_STYLE
    ds.dxf.dimscale = float(sc)
    ds.dxf.dimtxt = PAPER_TEXT_MM["dim"]
    ds.dxf.dimasz = 1.25
    ds.dxf.dimtsz = 0.0
    ds.dxf.dimexe = 1.2
    ds.dxf.dimexo = 1.0
    ds.dxf.dimgap = 0.65
    ds.dxf.dimdec = 0
    ds.dxf.dimtad = 1
    ds.dxf.dimtih = 0
    ds.dxf.dimtoh = 0
    ds.dxf.dimtix = 0
    ds.dxf.dimtmove = 2
    ds.dxf.dimclrd = 3
    ds.dxf.dimclre = 3
    ds.dxf.dimclrt = 7
    ds.dxf.dimlfac = 1.0
    ds.dxf.dimzin = 8
    ds.dxf.dimlwd = 13
    ds.dxf.dimlwe = 13
    try:
        ds.set_arrows(blk=ezdxf.ARROWS.architectural_tick)
    except Exception:
        ds.dxf.dimblk = "_ARCHTICK"
    return name


def setup_standard_dimstyles(doc: Any, scales: Sequence[int] = STANDARD_SCALES) -> None:
    """Tạo bộ DimStyle chuẩn cho tất cả tỷ lệ thông dụng (1/1, 1/25, 1/50, 1/75, 1/100)."""
    for sc in scales:
        ensure_dimstyle(doc, int(sc))


# ==============================================================================
# 3. PRIMITIVES ĐỒ HỌA CHUẨN LAYER & FONT TAHOMA
# ==============================================================================
def add_text(
    space: Any,
    text: Any,
    x: float,
    y: float,
    height: float,
    layer: str = "KC_TEXT",
    bold: bool = False,
    align: TextEntityAlignment = TextEntityAlignment.MIDDLE_CENTER,
    rotation: float = 0.0,
) -> Any:
    """Thêm dòng chữ Unicode Tahoma đúng layer & căn lề."""
    style = FONT_BOLD_STYLE if bold else FONT_REGULAR_STYLE
    ent = space.add_text(
        unicode_cad_text(text),
        dxfattribs={
            "layer": layer,
            "style": style,
            "height": float(height),
            "rotation": float(rotation),
        },
    )
    ent.set_placement((float(x), float(y)), align=align)
    return ent


def add_rect(
    space: Any,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    layer: str = "KC_NET_THAY",
    const_width: float = 0.0,
) -> Any:
    """Vẽ hình chữ nhật kín bằng LWPOLYLINE."""
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    attribs: Dict[str, Any] = {"layer": layer}
    if const_width > 0.0:
        attribs["const_width"] = float(const_width)
    return space.add_lwpolyline(pts, close=True, dxfattribs=attribs)


def add_solid_rect(
    space: Any,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    layer: str = "KC_COT_SOLID",
    color: int = 7,
) -> Any:
    """Tô đặc hình chữ nhật (dùng cho cột mặt bằng, biểu tượng nền đặc)."""
    hatch = space.add_hatch(dxfattribs={"layer": layer})
    hatch.set_solid_fill(color=color)
    hatch.paths.add_polyline_path([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], is_closed=True)
    return hatch


_CUSTOM_HATCH_DEFS: Dict[str, List[Tuple[float, Tuple[float, float], Tuple[float, float], List[float]]]] = {
    "AR-CONC": [
        (45.0, (0.0, 0.0), (0.0, 4.0), [1.2, -2.8]),
        (135.0, (0.8, 0.4), (0.0, 4.0), [1.0, -3.0]),
        (0.0, (1.5, 1.5), (0.0, 4.5), [0.5, -3.5]),
    ],
    "AR-SAND": [
        (0.0, (0.0, 0.0), (1.2, 2.0), [0.0, -2.4]),
        (0.0, (1.2, 1.0), (1.2, 2.0), [0.0, -2.4]),
    ],
    "ANSI31": [
        (45.0, (0.0, 0.0), (0.0, 3.175), []),
    ],
}


def add_pattern_rect(
    space: Any,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    pattern_name: str = "AR-CONC",
    pattern_scale: float = 1.0,
    angle: float = 0.0,
    layer: str = "KC_HATCH",
) -> Any:
    """Tô mặt cắt Hatch (AR-CONC cho BT lót, AR-SAND cho sàn nhấn WC, ANSI31 cho ban công)."""
    hatch = space.add_hatch(dxfattribs={"layer": layer})
    pname = str(pattern_name or "ANSI31").upper()
    sc = max(0.05, float(pattern_scale))
    ang = float(angle)
    try:
        hatch.set_pattern_fill(pname, scale=sc, angle=ang)
    except Exception as exc:
        logger.debug("Dùng định nghĩa hatch nội bộ cho %s: %s", pname, exc)
        pdef = _CUSTOM_HATCH_DEFS.get(pname, _CUSTOM_HATCH_DEFS["ANSI31"])
        hatch.set_pattern_fill(pname, scale=sc, angle=ang, definition=pdef)
    hatch.paths.add_polyline_path([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], is_closed=True)
    return hatch


def add_filled_dot(
    space: Any,
    cx: float,
    cy: float,
    radius: float,
    layer: str = "KC_THEP_CHU",
    color: int = 1,
) -> Any:
    """Vẽ chấm tròn đặc (điểm neo leader chỉ thanh thép hoặc tiết diện thanh thép)."""
    hatch = space.add_hatch(dxfattribs={"layer": layer})
    hatch.set_solid_fill(color=color)
    ep = hatch.paths.add_edge_path()
    ep.add_arc((float(cx), float(cy)), radius=float(radius), start_angle=0.0, end_angle=360.0)
    return hatch


# ==============================================================================
# 4. KHỞI TẠO 6 AUTOCAD BLOCK CHUẨN (TỶ LỆ GIẤY 1:1 MM)
# ==============================================================================
def _build_blk_truc(doc: Any) -> None:
    if "BLK_TRUC" in doc.blocks:
        return
    blk = doc.blocks.new(name="BLK_TRUC")
    r = PAPER_TEXT_MM["axis_diameter"] / 2.0  # 4.25 mm
    blk.add_circle((0.0, 0.0), r, dxfattribs={"layer": "KC_NET_THAY"})
    att = blk.add_attdef(
        tag="AXIS_ID",
        insert=(0.0, 0.0),
        text="1",
        dxfattribs={"layer": "KC_TEXT", "style": FONT_BOLD_STYLE, "height": 3.0},
    )
    att.set_placement((0.0, 0.0), align=TextEntityAlignment.MIDDLE_CENTER)


def _build_blk_caodo(doc: Any) -> None:
    if "BLK_CAODO" in doc.blocks:
        return
    blk = doc.blocks.new(name="BLK_CAODO")
    # Đỉnh tam giác tại (0, 0) chạm đúng bề mặt cao độ; nửa trái tô đặc chuẩn TCVN
    blk.add_lwpolyline([(0.0, 0.0), (-2.0, 2.8), (2.0, 2.8)], close=True, dxfattribs={"layer": "KC_DIM"})
    h = blk.add_hatch(dxfattribs={"layer": "KC_TEXT"})
    h.set_solid_fill(color=7)
    h.paths.add_polyline_path([(0.0, 0.0), (-2.0, 2.8), (0.0, 2.8)], is_closed=True)
    blk.add_line((-2.0, 2.8), (15.0, 2.8), dxfattribs={"layer": "KC_DIM"})
    att = blk.add_attdef(
        tag="ELEV",
        insert=(2.4, 4.1),
        text="±0.000",
        dxfattribs={"layer": "KC_TEXT", "style": FONT_REGULAR_STYLE, "height": PAPER_TEXT_MM["elevation"]},
    )
    att.set_placement((2.4, 4.1), align=TextEntityAlignment.MIDDLE_LEFT)


def _build_blk_sohieu(doc: Any) -> None:
    if "BLK_SOHIEU" in doc.blocks:
        return
    blk = doc.blocks.new(name="BLK_SOHIEU")
    r = PAPER_TEXT_MM["bar_mark_diameter"] / 2.0  # 2.0 mm
    blk.add_circle((0.0, 0.0), r, dxfattribs={"layer": "KC_NET_THAY"})
    att = blk.add_attdef(
        tag="MARK",
        insert=(0.0, 0.0),
        text="01",
        dxfattribs={"layer": "KC_TEXT", "style": FONT_BOLD_STYLE, "height": PAPER_TEXT_MM["bar_mark"]},
    )
    att.set_placement((0.0, 0.0), align=TextEntityAlignment.MIDDLE_CENTER)


def _build_blk_catngang(doc: Any) -> None:
    if "BLK_CATNGANG" in doc.blocks:
        return
    blk = doc.blocks.new(name="BLK_CATNGANG")
    blk.add_lwpolyline([(0.0, 0.0), (0.0, 6.0)], dxfattribs={"layer": "KC_NET_CAT", "const_width": 0.35})
    blk.add_line((0.0, 6.0), (4.2, 6.0), dxfattribs={"layer": "KC_NET_CAT"})
    h = blk.add_hatch(dxfattribs={"layer": "KC_NET_CAT"})
    h.set_solid_fill(color=7)
    h.paths.add_polyline_path([(4.2, 6.0), (2.2, 6.8), (2.2, 5.2)], is_closed=True)
    att = blk.add_attdef(
        tag="SEC_NO",
        insert=(1.8, 8.2),
        text="1",
        dxfattribs={"layer": "KC_TEXT", "style": FONT_BOLD_STYLE, "height": 2.4},
    )
    att.set_placement((1.8, 8.2), align=TextEntityAlignment.MIDDLE_CENTER)


def _build_blk_netgay(doc: Any) -> None:
    if "BLK_NETGAY" in doc.blocks:
        return
    blk = doc.blocks.new(name="BLK_NETGAY")
    # Nét cắt gãy dọc cao chuẩn 10mm tâm tại (0, 0); khi chèn nhân yscale = chiều cao thực / 10
    pts = [
        (0.0, -5.0),
        (0.0, -1.2),
        (-1.4, -0.5),
        (1.4, 0.5),
        (0.0, 1.2),
        (0.0, 5.0),
    ]
    blk.add_lwpolyline(pts, dxfattribs={"layer": "KC_NET_THAY"})


def _build_blk_khungten_a3_ng(doc: Any) -> None:
    """Dựng Block Khung tên A3 ngang (420x297mm) chuẩn Công ty TNHH Thiết kế và Thi công Xây dựng Nguyễn Gia."""
    if "BLK_KHUNGTEN_A3_NG" in doc.blocks:
        return
    blk = doc.blocks.new(name="BLK_KHUNGTEN_A3_NG")

    # 1. Đường mép giấy A3 (không in) & Khung viền bản vẽ ngoài + khung tên đáy
    add_rect(blk, 0.0, 0.0, A3_WIDTH_MM, A3_HEIGHT_MM, layer="KC_DEFPOINTS")
    add_rect(blk, FRAME_L, FRAME_B, FRAME_R, FRAME_T, layer="KC_KHUNGTEN", const_width=0.25)
    blk.add_line((FRAME_L, TB_TOP_Y), (FRAME_R, TB_TOP_Y), dxfattribs={"layer": "KC_KHUNGTEN"})

    # 2. Chia cột dải khung tên đáy (x = 10 -> 415, y = 5 -> 35)
    col_xs = [10.0, 82.0, 144.0, 206.0, 282.0, 326.0, 364.0, 415.0]
    for xc in col_xs[1:-1]:
        blk.add_line((xc, FRAME_B), (xc, TB_TOP_Y), dxfattribs={"layer": "KC_KHUNGTEN"})

    # Cột 1 (10..82): Bảng chỉnh sửa (NGÀY / CHỈNH SỬA)
    blk.add_line((32.0, FRAME_B), (32.0, TB_TOP_Y), dxfattribs={"layer": "KC_KHUNGTEN"})
    for ry in (29.0, 23.0, 17.0, 11.0):
        blk.add_line((10.0, ry), (82.0, ry), dxfattribs={"layer": "KC_KHUNGTEN"})
    add_text(blk, "NGÀY", 21.0, 32.0, height=1.6, layer="KC_TEXT", bold=True)
    add_text(blk, "NỘI DUNG CHỈNH SỬA", 57.0, 32.0, height=1.6, layer="KC_TEXT", bold=True)

    # Cột 2 (82..144): Chủ đầu tư & Địa điểm
    blk.add_line((82.0, 20.0), (144.0, 20.0), dxfattribs={"layer": "KC_KHUNGTEN"})
    add_text(blk, "CHỦ ĐẦU TƯ / OWNER", 84.0, 32.5, height=1.45, layer="KC_TEXT", bold=True, align=TextEntityAlignment.MIDDLE_LEFT)
    add_text(blk, "ĐỊA ĐIỂM / LOCATION", 84.0, 17.5, height=1.45, layer="KC_TEXT", bold=True, align=TextEntityAlignment.MIDDLE_LEFT)

    # Cột 3 (144..206): Tên công trình & Tên bản vẽ
    blk.add_line((144.0, 20.0), (206.0, 20.0), dxfattribs={"layer": "KC_KHUNGTEN"})
    add_text(blk, "TÊN CÔNG TRÌNH / PROJECT", 146.0, 32.5, height=1.45, layer="KC_TEXT", bold=True, align=TextEntityAlignment.MIDDLE_LEFT)
    add_text(blk, "TÊN BẢN VẼ / DRAWING TITLE", 146.0, 17.5, height=1.45, layer="KC_TEXT", bold=True, align=TextEntityAlignment.MIDDLE_LEFT)

    # Cột 4 (206..282): Thương hiệu Công ty TNHH Thiết kế - Thi công Xây dựng Nguyễn Gia
    # Logo chữ M cách điệu bên trái ô thương hiệu
    logo_pts = [(209.5, 13.0), (209.5, 29.0), (214.5, 21.0), (219.5, 29.0), (219.5, 13.0)]
    blk.add_lwpolyline(logo_pts, dxfattribs={"layer": "KC_THEP_CHU", "const_width": 0.9})
    add_text(blk, "CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG", 251.0, 29.8, height=1.55, layer="KC_TEXT", bold=True)
    add_text(blk, "NGUYỄN GIA", 251.0, 23.2, height=3.8, layer="KC_THEP_CHU", bold=True)
    add_text(blk, "GIÁM ĐỐC: KS. NGUYỄN QUANG MINH", 251.0, 15.0, height=1.8, layer="KC_TEXT", bold=True)
    add_text(blk, "ĐT: 0988.500.255 — TP. HỒ CHÍ MINH", 251.0, 9.2, height=1.55, layer="KC_TEXT")

    # Cột 5 (282..326): Chủ trì & Kỹ sư thiết kế
    blk.add_line((282.0, 20.0), (326.0, 20.0), dxfattribs={"layer": "KC_KHUNGTEN"})
    add_text(blk, "CHỦ TRÌ KẾT CẤU", 304.0, 32.2, height=1.45, layer="KC_TEXT", bold=True)
    add_text(blk, "KS. NGUYỄN QUANG MINH", 304.0, 25.0, height=1.7, layer="KC_TEXT", bold=True)
    add_text(blk, "THIẾT KẾ & TRIỂN KHAI", 304.0, 17.2, height=1.45, layer="KC_TEXT", bold=True)

    # Cột 6 (326..364): Phần mềm & Tiêu chuẩn
    blk.add_line((326.0, 20.0), (364.0, 20.0), dxfattribs={"layer": "KC_KHUNGTEN"})
    add_text(blk, "CÔNG CỤ THIẾT KẾ", 345.0, 32.2, height=1.45, layer="KC_TEXT", bold=True)
    add_text(blk, "nhapho_struct_boq", 345.0, 25.0, height=1.65, layer="KC_TEXT", bold=True)
    add_text(blk, "TIÊU CHUẨN", 345.0, 17.2, height=1.45, layer="KC_TEXT", bold=True)
    add_text(blk, "TCVN 5574:2018", 345.0, 10.2, height=1.65, layer="KC_TEXT", bold=True)

    # Cột 7 (364..415): Giai đoạn, Ngày, Tỷ lệ, Mã bản vẽ
    for ry in (24.5, 18.0, 12.0):
        blk.add_line((364.0, ry), (415.0, ry), dxfattribs={"layer": "KC_KHUNGTEN"})
    add_text(blk, "HỒ SƠ THIẾT KẾ", 389.5, 31.6, height=1.85, layer="KC_TEXT", bold=True)
    add_text(blk, "THI CÔNG", 389.5, 27.3, height=1.85, layer="KC_TEXT", bold=True)
    add_text(blk, "NGÀY:", 366.0, 21.2, height=1.45, layer="KC_TEXT", bold=True, align=TextEntityAlignment.MIDDLE_LEFT)
    add_text(blk, "TỶ LỆ:", 366.0, 15.0, height=1.45, layer="KC_TEXT", bold=True, align=TextEntityAlignment.MIDDLE_LEFT)
    add_text(blk, "MÃ BV:", 366.0, 8.5, height=1.55, layer="KC_TEXT", bold=True, align=TextEntityAlignment.MIDDLE_LEFT)

    # 3. Các ATTDEF động cho khung tên
    att_specs = [
        ("CLIENT_NAME", 84.0, 25.5, 1.9, False, TextEntityAlignment.MIDDLE_LEFT, "CHỦ ĐẦU TƯ"),
        ("PROJECT_LOCATION", 84.0, 10.8, 1.75, False, TextEntityAlignment.MIDDLE_LEFT, "TP. HỒ CHÍ MINH"),
        ("PROJECT_NAME", 175.0, 25.5, 2.1, True, TextEntityAlignment.MIDDLE_CENTER, "NHÀ PHỐ DÂN DỤNG"),
        ("SHEET_TITLE", 175.0, 10.8, 1.85, True, TextEntityAlignment.MIDDLE_CENTER, "THUYẾT MINH KẾT CẤU"),
        ("ENGINEER_NAME", 304.0, 10.2, 1.7, True, TextEntityAlignment.MIDDLE_CENTER, "KS. NGUYỄN QUANG MINH"),
        ("ISSUE_DATE", 394.0, 21.2, 1.8, False, TextEntityAlignment.MIDDLE_CENTER, "04/12/2026"),
        ("SCALE_TEXT", 394.0, 15.0, 1.9, True, TextEntityAlignment.MIDDLE_CENTER, "1/50"),
        ("SHEET_CODE", 395.0, 8.5, 2.8, True, TextEntityAlignment.MIDDLE_CENTER, "KC-01"),
    ]
    for tag, ax, ay, ah, is_b, align, default_txt in att_specs:
        att = blk.add_attdef(
            tag=tag,
            insert=(ax, ay),
            text=default_txt,
            dxfattribs={
                "layer": "KC_TEXT",
                "style": FONT_BOLD_STYLE if is_b else FONT_REGULAR_STYLE,
                "height": ah,
            },
        )
        att.set_placement((ax, ay), align=align)


def setup_standard_blocks(doc: Any) -> None:
    """Khởi tạo toàn bộ 6 AutoCAD Block chuẩn của Công ty Nguyễn Gia."""
    _build_blk_truc(doc)
    _build_blk_caodo(doc)
    _build_blk_sohieu(doc)
    _build_blk_catngang(doc)
    _build_blk_netgay(doc)
    _build_blk_khungten_a3_ng(doc)


def create_standard_dxf_doc(scales: Sequence[int] = STANDARD_SCALES) -> Any:
    """Khởi tạo tài liệu DXF R2010 hoàn chỉnh chuẩn thi công (mm, Tahoma, 12 Layer, DimStyle _ARCHTICK, 6 Block)."""
    doc = ezdxf.new("R2010", setup=True)
    doc.units = ezdxf.units.MM
    doc.header["$INSUNITS"] = 4
    doc.header["$MEASUREMENT"] = 1
    doc.header["$LWDISPLAY"] = 1
    doc.header["$LTSCALE"] = 1.0
    setup_standard_styles(doc)
    setup_standard_layers(doc)
    setup_standard_dimstyles(doc, scales=scales)
    setup_standard_blocks(doc)
    return doc


# ==============================================================================
# 5. HÀM CHÈN BLOCK CHUẨN (TRỤC, CAO ĐỘ, SỐ HIỆU, MẶT CẮT, NÉT GÃY, KHUNG TÊN)
# ==============================================================================
def _insert_block_attribs(
    msp: Any,
    block_name: str,
    insert_pt: Tuple[float, float],
    xscale: float,
    yscale: float,
    layer: str,
    values: Optional[Dict[str, str]] = None,
    rotation: float = 0.0,
) -> Any:
    ref = msp.add_blockref(
        block_name,
        (float(insert_pt[0]), float(insert_pt[1])),
        dxfattribs={
            "xscale": float(xscale),
            "yscale": float(yscale),
            "zscale": float(xscale),
            "rotation": float(rotation),
            "layer": layer,
        },
    )
    if values:
        clean_vals = {k: unicode_cad_text(v) for k, v in values.items()}
        ref.add_auto_attribs(clean_vals)
    return ref


def insert_axis_bubble(msp: Any, x: float, y: float, axis_label: str, scale: float) -> Any:
    """Chèn vòng tròn ký hiệu trục (Ø8.5mm trên giấy A3)."""
    return _insert_block_attribs(msp, "BLK_TRUC", (x, y), scale, scale, "KC_NET_THAY", {"AXIS_ID": axis_label})


def insert_elevation_mark(msp: Any, x: float, y: float, elev_str: str, scale: float) -> Any:
    """Chèn ký hiệu cao độ tam giác chuẩn TCVN (VD: +3.950, -0.050)."""
    return _insert_block_attribs(msp, "BLK_CAODO", (x, y), scale, scale, "KC_DIM", {"ELEV": elev_str})


def insert_bar_mark(msp: Any, x: float, y: float, mark_no: str, scale: float) -> Any:
    """Chèn vòng tròn số hiệu thanh thép (Ø4.0mm trên giấy A3, VD: 01, 02)."""
    return _insert_block_attribs(msp, "BLK_SOHIEU", (x, y), scale, scale, "KC_NET_THAY", {"MARK": mark_no})


def insert_section_cut_mark(
    msp: Any, x: float, y: float, sec_no: str, scale: float, rotation: float = 0.0
) -> Any:
    """Chèn ký hiệu mặt cắt ngang trên dầm/sàn (1, 2, 3...)."""
    return _insert_block_attribs(
        msp, "BLK_CATNGANG", (x, y), scale, scale, "KC_NET_CAT", {"SEC_NO": sec_no}, rotation=rotation
    )


def insert_breakline(
    msp: Any, cx: float, cy: float, length_mm: float, scale: float, rotation: float = 0.0
) -> Any:
    """Chèn nét cắt gãy (dùng khi ngắt dầm dài / cọc / cổ cột)."""
    yscale = max(float(scale), float(length_mm) / 10.0)
    return _insert_block_attribs(msp, "BLK_NETGAY", (cx, cy), scale, yscale, "KC_NET_THAY", rotation=rotation)


def _truncate_cad(text: str, max_len: int) -> str:
    s = unicode_cad_text(text)
    if len(s) <= max_len:
        return s
    return s[: max_len - 1].rstrip() + "…"


def insert_title_block_a3(
    msp: Any,
    ox: float,
    oy: float,
    scale: float,
    info: Optional[ProjectInfo],
    sheet_code: str,
    sheet_title: str,
    scale_text: Optional[str] = None,
) -> Any:
    """Chèn khung tên A3 Nguyễn Gia tại (ox, oy) nhân đúng tỷ lệ scale và điền tự động thông tin dự án."""
    proj_name = getattr(info, "project_name", None) if info is not None else None
    client_name = getattr(info, "client_name", None) if info is not None else None
    location = getattr(info, "location", None) if info is not None else None
    engineer = getattr(info, "engineer_name", None) if info is not None else None
    sc_lbl = scale_text or ("NTS" if int(round(scale)) == 1 else f"1/{int(round(scale))}")

    grade_suffix = ""
    if info is not None:
        try:
            grade = resolve_effective_building_grade(info)
            if grade:
                grade_suffix = f" ({grade})"
        except Exception:
            grade_suffix = ""

    vals = {
        "CLIENT_NAME": _truncate_cad(client_name or "CHỦ ĐẦU TƯ", 30),
        "PROJECT_LOCATION": _truncate_cad(location or "TP. HỒ CHÍ MINH", 32),
        "PROJECT_NAME": _truncate_cad((proj_name or "NHÀ PHỐ DÂN DỤNG").upper() + grade_suffix, 34),
        "SHEET_TITLE": _truncate_cad(sheet_title.upper(), 36),
        "ENGINEER_NAME": _truncate_cad(engineer or "KS. NGUYỄN QUANG MINH", 26),
        "ISSUE_DATE": datetime.now().strftime("%d/%m/%Y"),
        "SCALE_TEXT": sc_lbl,
        "SHEET_CODE": str(sheet_code).upper(),
    }
    return _insert_block_attribs(msp, "BLK_KHUNGTEN_A3_NG", (ox, oy), scale, scale, "KC_KHUNGTEN", vals)


# ==============================================================================
# 6. COLLISION ENGINE (CHỐNG ĐÈ CHỮ LEADER & CHỐNG ĐÈ SỐ DIM NGẮN)
# ==============================================================================
def resolve_vertical_label_collisions(
    y_targets: Sequence[float],
    text_height: float,
    min_gap_factor: float = 2.6,
    y_min: Optional[float] = None,
    y_max: Optional[float] = None,
) -> List[float]:
    """Tự dàn khoảng cách dọc trục Y (min_gap = 2.6 * text_height) để cụm leader chỉ thép không bao giờ đè chữ."""
    n = len(y_targets)
    if n <= 1:
        return [float(y) for y in y_targets]

    min_gap = max(1e-3, float(text_height) * float(min_gap_factor))
    indexed = sorted(enumerate(float(y) for y in y_targets), key=lambda it: it[1])
    ys = [it[1] for it in indexed]

    # Đẩy dần lên trên để bảo đảm mọi cặp kề nhau cách nhau >= min_gap
    for i in range(1, n):
        if ys[i] - ys[i - 1] < min_gap:
            ys[i] = ys[i - 1] + min_gap

    # Căn chỉnh lại trung tâm dịch chuyển để giữ nhãn gần vị trí mục tiêu ban đầu nhất
    orig_mid = 0.5 * (indexed[0][1] + indexed[-1][1])
    new_mid = 0.5 * (ys[0] + ys[-1])
    shift = orig_mid - new_mid
    ys = [y + shift for y in ys]

    if y_max is not None and ys[-1] > y_max:
        over = ys[-1] - float(y_max)
        ys = [y - over for y in ys]
    if y_min is not None and ys[0] < y_min:
        under = float(y_min) - ys[0]
        ys = [y + under for y in ys]

    result = [0.0] * n
    for (orig_idx, _), final_y in zip(indexed, ys):
        result[orig_idx] = round(final_y, 3)
    return result


def compute_dim_chain_text_offsets(
    coords: Sequence[float],
    scale: float,
    text_height_paper: float = 2.0,
) -> List[Tuple[float, float]]:
    """Tính độ dời (dh, dv) chống đè số cho chuỗi Dim liên tiếp có đoạn ngắn (VD: 200 | 50 | 1050)."""
    if len(coords) < 2:
        return []
    th_model = float(text_height_paper) * float(scale)
    n_seg = len(coords) - 1
    offsets: List[Tuple[float, float]] = [(0.0, 0.0)] * n_seg
    tight_flags: List[bool] = []
    seg_lens: List[float] = []

    for i in range(n_seg):
        seg_len = abs(float(coords[i + 1]) - float(coords[i]))
        seg_lens.append(seg_len)
        n_chars = max(2, len(str(int(round(seg_len)))))
        est_w = (n_chars * 0.72 + 1.0) * th_model
        tight_flags.append(seg_len < est_w)

    tight_run = 0
    for i in range(n_seg):
        if not tight_flags[i]:
            tight_run = 0
            continue
        # Đoạn ngắn ở 2 đầu chuỗi: đẩy nhẹ ra ngoài biên; nếu 2 đoạn ngắn kề nhau: so le lên/xuống
        if i == 0:
            dh = -0.55 * th_model
            dv = 0.0
        elif i == n_seg - 1:
            dh = 0.55 * th_model
            dv = 0.0
        else:
            dh = 0.0
            dv = 1.65 * th_model if (tight_run % 2 == 0) else -2.15 * th_model
        if i > 0 and tight_flags[i - 1]:
            dv = 1.75 * th_model if (tight_run % 2 == 1) else -2.20 * th_model
        offsets[i] = (round(dh, 2), round(dv, 2))
        tight_run += 1
    return offsets


def add_linear_dim(
    doc: Any,
    msp: Any,
    p1: Tuple[float, float],
    p2: Tuple[float, float],
    base: Tuple[float, float],
    scale: int,
    angle: float = 0.0,
    text_override: Optional[str] = None,
    text_shift: Tuple[float, float] = (0.0, 0.0),
) -> Any:
    """Vẽ 1 thực thể DIMENSION chuẩn AutoCAD (_ARCHTICK, NG_TAHOMA) và luôn gọi .render()."""
    ds_name = ensure_dimstyle(doc, scale)
    dim = msp.add_linear_dim(
        base=(float(base[0]), float(base[1])),
        p1=(float(p1[0]), float(p1[1])),
        p2=(float(p2[0]), float(p2[1])),
        angle=float(angle),
        dimstyle=ds_name,
        text=unicode_cad_text(text_override) if text_override is not None else "<>",
        dxfattribs={"layer": "KC_DIM"},
    )
    dh, dv = float(text_shift[0]), float(text_shift[1])
    if abs(dh) > 1e-3 or abs(dv) > 1e-3:
        try:
            dim.shift_text(dh, dv)
        except Exception as exc:
            logger.debug("Không thể dịch chữ Dim (%s, %s): %s", dh, dv, exc)
    dim.render()
    return dim


def add_dim_chain(
    doc: Any,
    msp: Any,
    coords: Sequence[float],
    ref_coord: float,
    dim_line_coord: float,
    scale: int,
    orientation: str = "H",
) -> List[Any]:
    """Vẽ cả chuỗi Dim ngang ('H') hoặc đứng ('V') tự chống đè các đoạn ngắn (50, 100, 200 mm)."""
    if len(coords) < 2:
        return []
    offsets = compute_dim_chain_text_offsets(coords, scale=float(scale))
    dims: List[Any] = []
    is_h = str(orientation).upper().startswith("H")
    for i in range(len(coords) - 1):
        c0, c1 = float(coords[i]), float(coords[i + 1])
        if abs(c1 - c0) < 1.0:
            continue
        if is_h:
            d = add_linear_dim(
                doc, msp, (c0, ref_coord), (c1, ref_coord),
                base=(0.5 * (c0 + c1), dim_line_coord),
                scale=scale, angle=0.0, text_shift=offsets[i],
            )
        else:
            d = add_linear_dim(
                doc, msp, (ref_coord, c0), (ref_coord, c1),
                base=(dim_line_coord, 0.5 * (c0 + c1)),
                scale=scale, angle=90.0, text_shift=offsets[i],
            )
        dims.append(d)
    return dims


def add_slab_rebar_with_hooks(
    msp: Any,
    p1: Tuple[float, float],
    p2: Tuple[float, float],
    layer_kind: str = "BOTTOM",
    hook_len_mm: float = 130.0,
    width_mm: float = 14.0,
    layer: str = "KC_THEP_CHU",
) -> List[Tuple[float, float]]:
    """Vẽ thanh thép sàn kèm móc uốn chuẩn TCVN 6084:2012.

    Quy ước mặt bằng thép sàn:
    - Lớp dưới (BOTTOM): móc quay lên trên (thanh ngang) hoặc sang phải (thanh đứng).
    - Lớp trên (TOP): móc quay xuống dưới (thanh ngang) hoặc sang trái (thanh đứng).
    """
    x1, y1 = float(p1[0]), float(p1[1])
    x2, y2 = float(p2[0]), float(p2[1])
    is_bottom = str(layer_kind).strip().upper() == "BOTTOM"
    hk = abs(float(hook_len_mm)) * (1.0 if is_bottom else -1.0)
    if abs(x2 - x1) >= abs(y2 - y1):
        xa, xb = (x1, x2) if x1 <= x2 else (x2, x1)
        ym = 0.5 * (y1 + y2)
        pts = [(xa, ym + hk), (xa, ym), (xb, ym), (xb, ym + hk)]
    else:
        ya, yb = (y1, y2) if y1 <= y2 else (y2, y1)
        xm = 0.5 * (x1 + x2)
        pts = [(xm + hk, ya), (xm, ya), (xm, yb), (xm + hk, yb)]
    msp.add_lwpolyline(pts, dxfattribs={"layer": layer, "const_width": float(width_mm)})
    return pts


def add_rebar_leader(
    msp: Any,
    x_bar: float,
    y_bar: float,
    x_tag: float,
    y_tag: float,
    mark_no: str,
    note: str,
    scale: float,
    anchor_style: str = "dot",
    add_shelf: bool = True,
) -> None:
    """Vẽ leader chỉ thanh thép chuẩn TCVN 6084:2012: chấm tròn/vạch chéo 45° + đường dẫn dừng biên vòng số hiệu + thanh đỡ chữ."""
    sc = float(scale)
    xb, yb = float(x_bar), float(y_bar)
    xt, yt = float(x_tag), float(y_tag)
    r_dot = 0.55 * sc
    r_mark = (PAPER_TEXT_MM["bar_mark_diameter"] / 2.0) * sc
    style_key = str(anchor_style or "dot").strip().lower()

    if style_key in ("dot", "both"):
        add_filled_dot(msp, xb, yb, r_dot, layer="KC_THEP_CHU", color=1)
    if style_key in ("tick45", "both"):
        tk = 0.85 * sc
        msp.add_line((xb - tk, yb - tk), (xb + tk, yb + tk), dxfattribs={"layer": "KC_THEP_CHU"})

    dist = math.hypot(xt - xb, yt - yb)
    if dist > r_mark + 1e-3:
        ux, uy = (xt - xb) / dist, (yt - yb) / dist
        x_end, y_end = xt - ux * r_mark, yt - uy * r_mark
        msp.add_line((xb, yb), (x_end, y_end), dxfattribs={"layer": "KC_DIM"})

    insert_bar_mark(msp, xt, yt, mark_no, sc)
    note_clean = format_rebar_callout_tcvn(note)
    if note_clean:
        to_right = xt >= xb
        sgn = 1.0 if to_right else -1.0
        th = paper_h("rebar_note", sc)
        if add_shelf:
            shelf_len = max(4.5 * sc, len(note_clean) * 0.62 * th + 1.4 * sc)
            x_sh0 = xt + sgn * r_mark
            x_sh1 = x_sh0 + sgn * shelf_len
            msp.add_line((x_sh0, yt), (x_sh1, yt), dxfattribs={"layer": "KC_DIM"})
            align = TextEntityAlignment.BOTTOM_LEFT if to_right else TextEntityAlignment.BOTTOM_RIGHT
            add_text(
                msp,
                note_clean,
                x_sh0 + sgn * 0.7 * sc,
                yt + 0.45 * sc,
                height=th,
                layer="KC_TEXT",
                align=align,
            )
        else:
            align = TextEntityAlignment.MIDDLE_LEFT if to_right else TextEntityAlignment.MIDDLE_RIGHT
            dx = (r_mark + 0.8 * sc) * sgn
            add_text(
                msp,
                note_clean,
                xt + dx,
                yt,
                height=th,
                layer="KC_TEXT",
                align=align,
            )


# ==============================================================================
# 7. QUẢN LÝ TỜ A3 & SINH PAPER SPACE LAYOUT KHÓA VIEWPORT (PUBLISH READY)
# ==============================================================================
@dataclass
class SheetSlot:
    sheet_code: str
    sheet_title: str
    scale: int
    ox: float
    oy: float
    draw_x0: float
    draw_y0: float
    draw_x1: float
    draw_y1: float
    layout_name: str

    @property
    def draw_w(self) -> float:
        return self.draw_x1 - self.draw_x0

    @property
    def draw_h(self) -> float:
        return self.draw_y1 - self.draw_y0


def recommend_plan_scale(
    width_mm: float,
    length_mm: float,
    margin_mm: float = 3400.0,
) -> int:
    """Tự động chọn tỷ lệ mặt bằng trên khổ A3: 1/50 nếu nhà <= 19m, tự nâng 1/75 hoặc 1/100 nếu dài hơn."""
    long_need = max(float(width_mm), float(length_mm)) + float(margin_mm)
    short_need = min(float(width_mm), float(length_mm)) + float(margin_mm)
    for sc in (50, 75, 100, 125, 150):
        if long_need <= DRAW_AREA_W * sc + 1e-6 and short_need <= DRAW_AREA_H * sc + 1e-6:
            return sc
    return 150


class A3SheetManager:
    """Điều phối sắp xếp tờ A3 trong Model Space và tự sinh Paper Space Layout khóa Viewport."""

    def __init__(self, doc: Any, info: Optional[ProjectInfo] = None, cols_per_row: int = 4) -> None:
        self.doc = doc
        self.msp = doc.modelspace()
        self.info = info
        self.cols_per_row = max(1, int(cols_per_row))
        self.sheets: List[SheetSlot] = []
        self._next_x: float = 0.0
        self._row_y: float = 0.0
        self._row_max_h: float = 0.0
        self._col_idx: int = 0

    def allocate_sheet(
        self,
        sheet_code: str,
        sheet_title: str,
        scale: int = 50,
        scale_text: Optional[str] = None,
    ) -> SheetSlot:
        sc = max(1, int(scale))
        ensure_dimstyle(self.doc, sc)
        w_model = A3_WIDTH_MM * sc
        h_model = A3_HEIGHT_MM * sc
        gap = max(2500.0, 40.0 * sc)

        if self._col_idx >= self.cols_per_row:
            self._col_idx = 0
            self._next_x = 0.0
            self._row_y -= (self._row_max_h + gap)
            self._row_max_h = 0.0

        ox = self._next_x
        oy = self._row_y
        self._next_x += w_model + gap
        self._row_max_h = max(self._row_max_h, h_model)
        self._col_idx += 1

        # Chèn khung tên A3 chuẩn Nguyễn Gia vào Model Space
        insert_title_block_a3(
            self.msp,
            ox=ox,
            oy=oy,
            scale=float(sc),
            info=self.info,
            sheet_code=sheet_code,
            sheet_title=sheet_title,
            scale_text=scale_text,
        )

        # Tạo Paper Space Layout A3 ngang + Viewport khóa tỷ lệ trên layer KC_DEFPOINTS
        layout_name = str(sheet_code).upper()
        if layout_name in self.doc.layouts:
            layout = self.doc.layouts.get(layout_name)
        else:
            layout = self.doc.layouts.new(layout_name)

        try:
            layout.page_setup(
                size=(A3_WIDTH_MM, A3_HEIGHT_MM),
                margins=(0.0, 0.0, 0.0, 0.0),
                units="mm",
                offset=(0.0, 0.0),
                rotation=0,
                scale=(1, 1),
                name="ISO_full_bleed_A3_(420.00_x_297.00_MM)",
                device="DWG To PDF.pc3",
            )
        except Exception as exc:
            logger.debug("Bỏ qua page_setup mặc định cho layout %s: %s", layout_name, exc)

        vp = layout.add_viewport(
            center=(A3_WIDTH_MM / 2.0, A3_HEIGHT_MM / 2.0),
            size=(A3_WIDTH_MM, A3_HEIGHT_MM),
            view_center_point=(ox + (A3_WIDTH_MM / 2.0) * sc, oy + (A3_HEIGHT_MM / 2.0) * sc),
            view_height=A3_HEIGHT_MM * sc,
            status=2,
            dxfattribs={"layer": "KC_DEFPOINTS"},
        )
        # 0x4000 (16384) = VSF_DISPLAY_LOCKED: khóa tỷ lệ viewport để bấm Batch Plot in thẳng
        vp.dxf.flags = int(getattr(vp.dxf, "flags", 0) or 0) | 16384

        # Dọn Layout1 trống mặc định của ezdxf sau khi đã có ít nhất 1 tờ KC-*
        if "Layout1" in self.doc.layouts and layout_name != "Layout1":
            try:
                l1 = self.doc.layouts.get("Layout1")
                if len(l1) <= 1:
                    self.doc.layouts.delete("Layout1")
            except Exception as exc:
                logger.debug("Không thể xóa Layout1 mặc định: %s", exc)

        slot = SheetSlot(
            sheet_code=layout_name,
            sheet_title=sheet_title,
            scale=sc,
            ox=ox,
            oy=oy,
            draw_x0=ox + DRAW_AREA_L * sc,
            draw_y0=oy + DRAW_AREA_B * sc,
            draw_x1=ox + DRAW_AREA_R * sc,
            draw_y1=oy + DRAW_AREA_T * sc,
            layout_name=layout_name,
        )
        self.sheets.append(slot)
        return slot
