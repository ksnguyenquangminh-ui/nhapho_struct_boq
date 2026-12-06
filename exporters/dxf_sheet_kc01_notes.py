"""Tờ bản vẽ KC-01: Thuyết minh & Quy định kỹ thuật thi công kết cấu chung (khổ A3, font Tahoma Unicode).

Bám sát bố cục và tiêu chuẩn của mẫu tm.pdf Công ty Nguyễn Gia, đồng thời tự động đồng bộ:
- Cấp độ bền bê tông kết cấu & bê tông lót của dự án (kèm quy đổi mác M200/M250/M350/M400).
- Mác cốt thép chủ, thép sàn, thép đai (kèm cường độ tính toán Rs theo TCVN 5574:2018).
- Hệ tiêu chuẩn TCVN hiện hành: TCVN 2737:2023, TCVN 5574:2018, TCVN 9386:2012, TCVN 9362:2012, TCVN 10304:2025.
- Lớp bê tông bảo vệ, quy định tạo độ vồng cốp pha, bảng tỷ lệ nối chồng, bảng uốn móc 180°/90° (Ø10..Ø32) & hình vẽ vector.
"""

from __future__ import annotations

import io
import textwrap
from typing import (
    Any,
    Dict,
    Optional,
    Sequence,
    Tuple,
)

from ezdxf.enums import TextEntityAlignment

from exporters.cad_standards import (
    A3SheetManager,
    SheetSlot,
    add_rect,
    add_text,
    create_standard_dxf_doc,
    unicode_cad_text,
)
from models.project_model import ProjectInfo

_CONC_MAC_MAP: Dict[str, str] = {
    "B7.5": "B7.5 (M100)",
    "B10": "B10 (M150)",
    "B12.5": "B12.5 (M150)",
    "B15": "B15 (M200)",
    "B20": "B20 (M250)",
    "B25": "B25 (M350)",
    "B30": "B30 (M400)",
    "B35": "B35 (M450)",
    "B40": "B40 (M500)",
}

_REBAR_RS_MAP: Dict[str, Tuple[str, int]] = {
    "CB240-T": ("Thép trơn", 210),
    "CB300-T": ("Thép trơn", 260),
    "CB300-V": ("Thép vằn", 260),
    "CB400-V": ("Thép vằn", 350),
    "CB500-V": ("Thép vằn", 435),
}

# Bảng quy cách uốn cong & chiều dài móc 180° / 90° theo đường kính (mm)
_HOOK_BEND_ROWS: Tuple[Tuple[str, str, str, str], ...] = (
    ("Ø10", "50", "150", "160"),
    ("Ø12", "60", "180", "210"),
    ("Ø14", "70", "190", "230"),
    ("Ø16", "80", "200", "250"),
    ("Ø18", "100", "210", "270"),
    ("Ø20", "120", "250", "310"),
    ("Ø22", "140", "280", "360"),
    ("Ø25", "160", "320", "410"),
    ("Ø28", "230", "430", "490"),
    ("Ø32", "260", "480", "550"),
)


def _fmt_conc(grade: str) -> str:
    g = str(grade or "B25").strip().upper()
    return _CONC_MAC_MAP.get(g, g)


def _fmt_rebar(grade: str) -> str:
    from exporters.cad_standards import normalize_rebar_grade_tcvn

    g = normalize_rebar_grade_tcvn(grade, default="CB400-V")
    kind, rs = _REBAR_RS_MAP.get(g, ("Thép vằn", 350))
    return f"{g} ({kind}, Rs = {rs} MPa)"


def _draw_section_header(msp: Any, x: float, y: float, w: float, text: str) -> float:
    add_text(msp, text, x, y, height=2.5, layer="KC_TEXT", bold=True, align=TextEntityAlignment.MIDDLE_LEFT)
    msp.add_line((x, y - 1.9), (x + w, y - 1.9), dxfattribs={"layer": "KC_KHUNGTEN"})
    return y - 4.4


def _draw_subheading(msp: Any, x: float, y: float, text: str) -> float:
    add_text(msp, text, x, y, height=2.15, layer="KC_TEXT", bold=True, align=TextEntityAlignment.MIDDLE_LEFT)
    return y - 3.6


def _draw_wrapped_paragraph(
    msp: Any,
    x: float,
    y: float,
    text: str,
    max_chars: int = 74,
    height: float = 1.85,
    line_step: float = 3.05,
    indent_next: float = 0.0,
) -> float:
    lines = textwrap.wrap(unicode_cad_text(text), width=max_chars) or [""]
    cur_y = y
    for idx, ln in enumerate(lines):
        dx = indent_next if idx > 0 else 0.0
        add_text(msp, ln, x + dx, cur_y, height=height, layer="KC_TEXT", align=TextEntityAlignment.MIDDLE_LEFT)
        cur_y -= line_step
    return cur_y - 0.6


def _draw_compact_table(
    msp: Any,
    x: float,
    y_top: float,
    col_widths: Sequence[float],
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    row_h: float = 4.4,
    hdr_h: float = 5.0,
    font_h: float = 1.75,
    col_aligns: Optional[Sequence[TextEntityAlignment]] = None,
) -> float:
    tot_w = sum(col_widths)
    cur_y = y_top

    # Header row
    add_rect(msp, x, cur_y - hdr_h, x + tot_w, cur_y, layer="KC_NET_THAY")
    cx = x
    for idx, (cw, htxt) in enumerate(zip(col_widths, headers)):
        if idx > 0:
            msp.add_line((cx, cur_y), (cx, cur_y - hdr_h), dxfattribs={"layer": "KC_NET_THAY"})
        add_text(msp, htxt, cx + cw * 0.5, cur_y - hdr_h * 0.5, height=font_h, layer="KC_TEXT", bold=True)
        cx += cw
    cur_y -= hdr_h

    # Data rows
    for row in rows:
        add_rect(msp, x, cur_y - row_h, x + tot_w, cur_y, layer="KC_NET_THAY")
        cx = x
        for idx, (cw, val) in enumerate(zip(col_widths, row)):
            if idx > 0:
                msp.add_line((cx, cur_y), (cx, cur_y - row_h), dxfattribs={"layer": "KC_NET_THAY"})
            al = (
                col_aligns[idx]
                if col_aligns and idx < len(col_aligns)
                else (TextEntityAlignment.MIDDLE_LEFT if idx == 0 else TextEntityAlignment.MIDDLE_CENTER)
            )
            tx = (cx + 1.4) if al == TextEntityAlignment.MIDDLE_LEFT else (cx + cw * 0.5)
            add_text(msp, val, tx, cur_y - row_h * 0.5, height=font_h, layer="KC_TEXT", align=al)
            cx += cw
        cur_y -= row_h
    return cur_y - 2.2


def _draw_hook_diagrams_vector(msp: Any, x0: float, y_top: float, w: float) -> float:
    """Vẽ 3 sơ đồ vector minh họa uốn móc 180°, uốn móc 90° và móc đai 135° chuẩn TCVN 5574:2018."""
    box_h = 26.0
    add_rect(msp, x0, y_top - box_h, x0 + w, y_top, layer="KC_NET_THAY")
    add_text(
        msp,
        "MINH HỌA QUY CÁCH UỐN MÓC CỐT THÉP (TCVN 5574:2018)",
        x0 + w * 0.5,
        y_top - 3.2,
        height=1.8,
        layer="KC_TEXT",
        bold=True,
    )

    y_mid = y_top - 14.5
    # 1. Móc 180° (bên trái)
    hx1 = x0 + 8.0
    msp.add_lwpolyline([(hx1, y_mid - 3.5), (hx1 + 22.0, y_mid - 3.5)], dxfattribs={"layer": "KC_THEP_CHU", "const_width": 0.45})
    msp.add_arc((hx1 + 22.0, y_mid - 0.8), radius=2.7, start_angle=-90.0, end_angle=90.0, dxfattribs={"layer": "KC_THEP_CHU"})
    msp.add_lwpolyline([(hx1 + 22.0, y_mid + 1.9), (hx1 + 14.0, y_mid + 1.9)], dxfattribs={"layer": "KC_THEP_CHU", "const_width": 0.45})
    add_text(msp, "MÓC 180° (≥4d & ≥65)", hx1 + 12.0, y_top - box_h + 3.5, height=1.65, layer="KC_TEXT")

    # 2. Móc 90° (ở giữa)
    hx2 = x0 + w * 0.38
    msp.add_lwpolyline(
        [(hx2, y_mid - 3.5), (hx2 + 20.0, y_mid - 3.5), (hx2 + 20.0, y_mid + 5.5)],
        dxfattribs={"layer": "KC_THEP_CHU", "const_width": 0.45},
    )
    add_text(msp, "MÓC 90° (≥12d)", hx2 + 12.0, y_top - box_h + 3.5, height=1.65, layer="KC_TEXT")

    # 3. Móc đai 135° (bên phải)
    hx3 = x0 + w * 0.72
    add_rect(msp, hx3, y_mid - 4.5, hx3 + 14.0, y_mid + 5.5, layer="KC_THEP_DAI", const_width=0.3)
    msp.add_line((hx3 + 14.0, y_mid + 5.5), (hx3 + 9.8, y_mid + 1.3), dxfattribs={"layer": "KC_THEP_DAI"})
    msp.add_line((hx3 + 12.6, y_mid + 5.5), (hx3 + 8.4, y_mid + 1.3), dxfattribs={"layer": "KC_THEP_DAI"})
    add_text(msp, "ĐAI 135° (≥10d & ≥75)", hx3 + 7.5, y_top - box_h + 3.5, height=1.65, layer="KC_TEXT")

    return y_top - box_h - 2.0


def draw_kc01_general_notes_sheet(
    doc: Any,
    sheet_manager: A3SheetManager,
    info: ProjectInfo,
    sheet_code: str = "KC-01",
) -> SheetSlot:
    """Dựng hoàn chỉnh tờ bản vẽ KC-01 (Thuyết minh & Ghi chú kỹ thuật kết cấu chung) trên khung A3."""
    slot = sheet_manager.allocate_sheet(
        sheet_code=sheet_code,
        sheet_title="THUYẾT MINH & GHI CHÚ KẾT CẤU CHUNG",
        scale=1,
        scale_text="NTS",
    )
    msp = doc.modelspace()
    x0, y0, x1, y1 = slot.draw_x0, slot.draw_y0, slot.draw_x1, slot.draw_y1
    cx_sheet = 0.5 * (x0 + x1)

    conc_str = _fmt_conc(info.materials.concrete_grade)
    lean_str = _fmt_conc(info.materials.lean_concrete_grade)
    main_reb_str = _fmt_rebar(info.materials.main_rebar_grade)
    slab_reb_str = _fmt_rebar(info.materials.slab_rebar_grade)
    stir_reb_str = _fmt_rebar(info.materials.stirrup_rebar_grade)
    has_basement = bool(getattr(info, "basement", None) is not None and info.basement.enabled)

    # Tiêu đề lớn tờ KC-01
    add_text(
        msp,
        "PHẦN THUYẾT MINH & YÊU CẦU KỸ THUẬT THI CÔNG KẾT CẤU CHUNG",
        cx_sheet,
        y1 - 3.5,
        height=3.8,
        layer="KC_TEXT",
        bold=True,
    )
    add_text(
        msp,
        f"Công trình: {info.project_name} | BT kết cấu: {conc_str} | BT lót: {lean_str} | Thép chủ: {info.materials.main_rebar_grade}",
        cx_sheet,
        y1 - 8.2,
        height=2.0,
        layer="KC_TEXT",
    )
    msp.add_line((x0, y1 - 10.6), (x1, y1 - 10.6), dxfattribs={"layer": "KC_KHUNGTEN"})

    # Bố cục 3 cột cân đối trong vùng vẽ hữu ích (rộng 397mm)
    gap = 6.5
    col_w = (slot.draw_w - 2.0 * gap) / 3.0  # ~128.0 mm / cột
    c1_x = x0
    c2_x = c1_x + col_w + gap
    c3_x = c2_x + col_w + gap
    y_start = y1 - 14.5

    # Đường phân cột nhẹ thẩm mỹ
    for div_x in (c1_x + col_w + gap * 0.5, c2_x + col_w + gap * 0.5):
        msp.add_line((div_x, y0 + 2.0), (div_x, y1 - 12.0), dxfattribs={"layer": "KC_NET_DUT"})

    # ==========================================================================
    # CỘT 1: A. QUY ƯỚC KỸ THUẬT, TIÊU CHUẨN, TẢI TRỌNG, QUY ĐỊNH & CỐP PHA
    # ==========================================================================
    y = y_start
    y = _draw_wrapped_paragraph(
        msp, c1_x, y,
        "Các ghi chú chung dưới đây là một phần bắt buộc của hồ sơ thi công kết cấu. Nếu nội dung ghi chú chung khác với bản vẽ chi tiết cấu kiện thì lấy bản vẽ chi tiết làm chuẩn.",
        max_chars=74, height=1.8, line_step=2.9,
    )
    y -= 1.0
    y = _draw_section_header(msp, c1_x, y, col_w, "A. QUY ƯỚC KỸ THUẬT & TIÊU CHUẨN ÁP DỤNG")
    y = _draw_subheading(msp, c1_x, y, "I. Tiêu chuẩn thiết kế & thi công hiện hành:")
    std_rows = [
        ("Tải trọng và tác động", "TCVN 2737:2023"),
        ("Kết cấu bê tông và BTCT", "TCVN 5574:2018"),
        ("Thiết kế công trình chịu động đất", "TCVN 9386:2012"),
        ("Thiết kế nền nhà và công trình", "TCVN 9362:2012"),
        ("Thiết kế móng cọc BTCT", "TCVN 10304:2025"),
        ("Ký hiệu cốt thép bản vẽ", "TCVN 6084:2012"),
        ("Thi công và nghiệm thu BTCT", "TCVN 4453:1995"),
    ]
    y = _draw_compact_table(
        msp, c1_x, y, [82.0, col_w - 82.0],
        ["Hạng mục áp dụng", "Tiêu chuẩn"], std_rows, row_h=4.2, hdr_h=4.6, font_h=1.7,
    )

    y = _draw_subheading(msp, c1_x, y, "II. Tải trọng thiết kế tham chiếu (TCVN 2737:2023):")
    load_rows = [
        ("Bê tông cốt thép / Vữa trát", "25.0 / 18.0 kN/m³ (γ=1.1)"),
        ("Tường gạch dày 100 / 200mm", "1.8 / 3.3 kN/m² (γ=1.1)"),
        ("Hoạt tải phòng ở / Căn hộ", "1.50 kN/m² (150 kg/m²)"),
        ("Hoạt tải WC / Văn phòng / Ban công", "2.00 kN/m² (200 kg/m²)"),
        ("Hoạt tải Cầu thang / Hành lang", "3.00 kN/m² (300 kg/m²)"),
        ("Hoạt tải Sân thượng / Mái BTCT", "1.50 / 0.75 kN/m²"),
    ]
    y = _draw_compact_table(
        msp, c1_x, y, [72.0, col_w - 72.0],
        ["Loại tải trọng", "Giá trị tiêu chuẩn"], load_rows, row_h=4.2, hdr_h=4.6, font_h=1.7,
    )

    y = _draw_subheading(msp, c1_x, y, "III. Quy định chung ngoài công trường:")
    for line in (
        "1. Trước khi thi công phải đối chiếu đồng bộ bản vẽ Kết cấu với Kiến trúc và M&E; báo ngay đơn vị thiết kế nếu có sai khác.",
        "2. Đơn vị kích thước trên bản vẽ là milimét (mm); cao độ là mét (m).",
        "3. Cao độ ghi trên bản vẽ kết cấu là cao độ mặt trên bê tông hoàn thiện kết cấu (cốt ±0.000 tính tại mặt sàn BTCT nền trệt).",
        "4. Trục các cấu kiện trùng trục định vị công trình trừ khi có ghi chú ép biên tường minh.",
    ):
        y = _draw_wrapped_paragraph(msp, c1_x, y, line, max_chars=74, height=1.8, line_step=2.95, indent_next=3.0)

    y -= 0.8
    y = _draw_subheading(msp, c1_x, y, "IV. Công tác cốp pha & tạo độ vồng thi công:")
    for line in (
        "1. Dầm và sàn nhịp vượt trên 4.0m phải tạo độ vồng cốp pha trước ở giữa nhịp bằng L/400.",
        "2. Toàn bộ dầm công-xôn, sàn ban công phải tạo độ vồng trước bằng max(15mm, L/500).",
        "3. Chỉ được tháo dỡ cốp pha dầm/sàn công-xôn khi bê tông đạt 100% cường độ thiết kế (28 ngày hoặc có mẫu thí nghiệm nén đạt).",
    ):
        y = _draw_wrapped_paragraph(msp, c1_x, y, line, max_chars=74, height=1.8, line_step=2.95, indent_next=3.0)

    # ==========================================================================
    # CỘT 2: B. KẾT CẤU BÊ TÔNG CỐT THÉP (CƯỜNG ĐỘ, CẤP PHỐI, THÉP & LỚP BẢO VỆ)
    # ==========================================================================
    y = y_start
    y = _draw_section_header(msp, c2_x, y, col_w, "B. KẾT CẤU BÊ TÔNG CỐT THÉP")
    y = _draw_subheading(msp, c2_x, y, "I. Cấp độ bền bê tông sử dụng cho dự án:")
    conc_rows = [
        ("Móng, Đài cọc, Cổ cột, Giằng móng / ĐK", conc_str),
        ("Cột, Vách, Dầm khung, Sàn, Cầu thang", conc_str),
        ("Lanh tô, Bổ trụ, Sê-nô, Cấu kiện phụ", conc_str),
        ("Bê tông lót móng, đà kiềng (dày 100mm)", lean_str),
    ]
    if has_basement:
        conc_rows.insert(1, ("Vách & Bản đáy Tầng hầm (chống thấm)", f"{conc_str} / W8"))
    y = _draw_compact_table(
        msp, c2_x, y, [80.0, col_w - 80.0],
        ["Loại cấu kiện", "Cấp độ bền (Mác)"], conc_rows, row_h=4.4, hdr_h=4.8, font_h=1.7,
    )

    y = _draw_wrapped_paragraph(
        msp, c2_x, y,
        "- Bê tông thương phẩm phải kiểm tra độ sụt trước khi bơm và đúc tối thiểu 01 tổ mẫu (3 viên) cho mỗi đợt đổ.",
        max_chars=74, height=1.8, line_step=2.9, indent_next=2.2,
    )
    y = _draw_wrapped_paragraph(
        msp, c2_x, y,
        "- Các cấu kiện tiếp xúc nước (bể ngầm, vách tầng hầm, sàn mái, WC) trộn phụ gia chống thấm đạt mác W8 và đặt băng cản nước PVC tại mạch ngừng.",
        max_chars=74, height=1.8, line_step=2.9, indent_next=2.2,
    )

    y = _draw_subheading(msp, c2_x, y, "Tỷ lệ cấp phối tham khảo trộn máy công trường (thùng 18L):")
    mix_rows = [
        ("B15 (M200)", "1 bao XM 50kg", "4 thùng cát", "6 thùng đá 1×2"),
        ("B20 (M250)", "1 bao XM 50kg", "3 thùng cát", "5 thùng đá 1×2"),
        ("B25 (M350)", "1 bao XM 50kg", "2 thùng cát", "4 thùng đá 1×2"),
    ]
    y = _draw_compact_table(
        msp, c2_x, y, [27.0, 31.0, 31.0, col_w - 89.0],
        ["Cấp BT", "Xi măng", "Cát vàng", "Đá dăm"], mix_rows, row_h=4.2, hdr_h=4.6, font_h=1.68,
    )

    y = _draw_subheading(msp, c2_x, y, "II. Chủng loại & cường độ cốt thép (TCVN 5574:2018):")
    reb_rows = [
        ("Thép đai, cấu tạo (≤ Ø8)", stir_reb_str),
        ("Thép sàn, cầu thang", slab_reb_str),
        ("Thép chủ cột, dầm, móng", main_reb_str),
    ]
    y = _draw_compact_table(
        msp, c2_x, y, [50.0, col_w - 50.0],
        ["Nhóm cốt thép", "Mác thép & Cường độ Rs"], reb_rows, row_h=4.5, hdr_h=4.8, font_h=1.7,
    )
    y = _draw_wrapped_paragraph(
        msp, c2_x, y,
        "- Chỉ cho phép thay đổi sang loại cốt thép có cường độ tương đương hoặc cao hơn khi có xác nhận bằng văn bản của Tư vấn thiết kế.",
        max_chars=74, height=1.8, line_step=2.9, indent_next=2.2,
    )

    y = _draw_subheading(msp, c2_x, y, "III. Lớp bê tông bảo vệ cốt thép tối thiểu a0 (mm):")
    cov_rows = [
        ("Bản sàn, Bản cầu thang bộ", "20 mm"),
        ("Dầm khung, Dầm phụ, Giằng tường", "25 mm"),
        ("Cột khung, Cổ cột tầng trệt", "30 mm"),
        ("Móng, Đài cọc, Đà kiềng (có BT lót 100)", "40 – 50 mm"),
        ("Móng tiếp xúc trực tiếp nền đất", "70 mm"),
        ("Vách tầng hầm, Bể nước ngầm (mặt tiếp xúc đất)", "35 – 40 mm"),
    ]
    y = _draw_compact_table(
        msp, c2_x, y, [92.0, col_w - 92.0],
        ["Loại cấu kiện (tính từ mép bê tông đến mép thép)", "a0 tối thiểu"],
        cov_rows, row_h=4.3, hdr_h=4.8, font_h=1.7,
    )

    # ==========================================================================
    # CỘT 3: C. CÔNG TÁC CỐT THÉP (NỐI CHỒNG, NEO & BẢNG UỐN MÓC 180°/90°)
    # ==========================================================================
    y = y_start
    y = _draw_section_header(msp, c3_x, y, col_w, "C. CÔNG TÁC GIA CÔNG, NEO & NỐI CỐT THÉP")
    y = _draw_subheading(msp, c3_x, y, "I. Tỷ lệ tối đa số thanh được nối tại một mặt cắt:")
    splice_rows = [
        ("Nối buộc chồng (lap splice)", "≤ 25% (thép trơn) / ≤ 50% (gân)", "≤ 50%"),
        ("Nối hàn / Coupler (khi có duyệt)", "≤ 50%", "Không hạn chế"),
    ]
    y = _draw_compact_table(
        msp, c3_x, y, [48.0, 50.0, col_w - 98.0],
        ["Hình thức nối", "Vùng chịu kéo", "Vùng chịu nén"],
        splice_rows, row_h=4.6, hdr_h=4.8, font_h=1.65,
    )

    y = _draw_subheading(msp, c3_x, y, "II. Chiều dài neo, nối chồng & vị trí cắt nối chuẩn TCVN:")
    for line in (
        "1. Chiều dài neo tối thiểu: lan ≥ 35d (vùng kéo) và ≥ 25d (vùng nén).",
        "2. Chiều dài nối chồng tối thiểu: l_lap ≥ 40d (vùng kéo) và ≥ 30d (vùng nén), tối thiểu 300mm.",
        "3. Dầm khung: Thép lớp trên nối ở giữa nhịp (L/2); thép lớp dưới nối ở vùng gối (≤ L/4). Không nối quá 50% số thanh trên 1 mặt cắt.",
        "4. Cột khung: Nối thép dọc ngoài vùng khớp dẻo H/6 đầu/chân cột; tăng cường đai dày a100 tại vùng nối và trong nút khung.",
        "5. Cốt đai kín uốn móc 135°, đoạn thẳng móc ≥ 10d và ≥ 75mm.",
    ):
        y = _draw_wrapped_paragraph(msp, c3_x, y, line, max_chars=74, height=1.8, line_step=2.9, indent_next=3.0)

    y -= 0.8
    y = _draw_subheading(msp, c3_x, y, "III. Bảng quy cách uốn móc 180° và 90° theo đường kính (mm):")
    y = _draw_compact_table(
        msp,
        c3_x,
        y,
        [24.0, 34.0, 35.0, col_w - 93.0],
        ["Đ.Kính", "ĐK uốn D", "Móc 180°", "Móc 90°"],
        _HOOK_BEND_ROWS,
        row_h=4.0,
        hdr_h=4.6,
        font_h=1.7,
        col_aligns=[
            TextEntityAlignment.MIDDLE_CENTER,
            TextEntityAlignment.MIDDLE_CENTER,
            TextEntityAlignment.MIDDLE_CENTER,
            TextEntityAlignment.MIDDLE_CENTER,
        ],
    )

    # Hình minh họa vector 3 kiểu móc uốn ngay dưới bảng
    _draw_hook_diagrams_vector(msp, c3_x, y, col_w)
    return slot


def export_kc01_general_notes_dxf_bytes(info: ProjectInfo, sheet_code: str = "KC-01") -> bytes:
    """Xuất độc lập tờ KC-01 (Thuyết minh & Ghi chú kết cấu chung) dưới dạng bytes .dxf sẵn sàng in A3."""
    doc = create_standard_dxf_doc()
    mgr = A3SheetManager(doc, info=info)
    draw_kc01_general_notes_sheet(doc, mgr, info, sheet_code=sheet_code)
    buf = io.StringIO()
    doc.write(buf)
    return buf.getvalue().encode("utf-8")
