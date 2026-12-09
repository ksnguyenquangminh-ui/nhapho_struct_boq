"""Khung tên A3 chuẩn Nguyễn Gia và bộ quản lý bố cục bản vẽ A3SheetManager."""

from __future__ import annotations
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import (
    Any,
    List,
    Optional,
)
from ezdxf.enums import TextEntityAlignment
from models.project_model import ProjectInfo, resolve_effective_building_grade

logger = logging.getLogger(__name__)


def _build_blk_khungten_a3_ng(doc: Any) -> None:
    """Dựng Block Khung tên A3 ngang (420x297mm) chuẩn Công ty TNHH Thiết kế và Thi công Xây dựng Nguyễn Gia."""
    from exporters.cad_standards import A3_HEIGHT_MM, A3_WIDTH_MM, FONT_BOLD_STYLE, FONT_REGULAR_STYLE, FRAME_B, FRAME_L, FRAME_R, FRAME_T, TB_TOP_Y, add_rect, add_text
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

def _truncate_cad(text: str, max_len: int) -> str:
    from exporters.cad_standards import unicode_cad_text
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
    from exporters.cad_standards import _insert_block_attribs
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
    from exporters.cad_standards import DRAW_AREA_H, DRAW_AREA_W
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
        from exporters.cad_standards import A3_HEIGHT_MM, A3_WIDTH_MM, DRAW_AREA_B, DRAW_AREA_L, DRAW_AREA_R, DRAW_AREA_T, ensure_dimstyle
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
