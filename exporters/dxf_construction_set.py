"""Bộ hợp nhất xuất trọn bộ bản vẽ kết cấu thi công AutoCAD (.dxf) chuẩn Việt Nam (KC-01 -> KC-xx).

Đặc điểm kỹ thuật:
- Toàn bộ tờ bản vẽ KC-01 -> KC-xx nằm gọn trong 1 file .dxf duy nhất, đánh mã tờ liên tục không nhảy cóc.
- Mỗi tờ đều có khung tên A3 ngang Công ty Nguyễn Gia, font Tahoma Unicode (Ø), 12 Layer + Lineweight chuẩn in monochrome.ctb, Dim _ARCHTICK.
- Tự sinh sẵn đầy đủ Paper Space Layouts (KC-01, KC-02, ..., KC-xx) gắn Viewport khóa tỷ lệ trên KC_DEFPOINTS để mở AutoCAD bấm Batch Plot in thẳng.
"""

from __future__ import annotations

import io
import logging
from typing import Any, Dict, List, Optional, Tuple

from core.rebar_bbs_generator import generate_project_bbs_items
from exporters.cad_standards import A3SheetManager, SheetSlot, create_standard_dxf_doc
from exporters.dxf_sheet_beam_slab_plans import draw_beam_plan_sheets, draw_slab_rebar_plan_sheets
from exporters.dxf_sheet_beams_cols import draw_beam_detail_sheets, draw_column_sheets
from exporters.dxf_sheet_complex_details import draw_complex_details_sheet
from exporters.dxf_sheet_foundations import draw_foundation_detail_sheets, draw_foundation_plan_sheet
from exporters.dxf_sheet_kc01_notes import draw_kc01_general_notes_sheet
from exporters.dxf_sheet_stair_aux_bbs import (
    draw_aux_structures_sheet,
    draw_bbs_cad_sheets,
    draw_stair_detail_sheet,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults

logger = logging.getLogger(__name__)


def _collect_bbs_items(
    info: ProjectInfo,
    results: ProjectResults,
    boq_settings: Optional[Any] = None,
) -> List[Any]:
    try:
        if boq_settings is not None:
            return generate_project_bbs_items(
                info,
                results,
                tie_beam_b_mm=int(getattr(boq_settings, "tie_beam_b_mm", 200) or 200),
                tie_beam_h_mm=int(getattr(boq_settings, "tie_beam_h_mm", 350) or 350),
                tie_beam_d_mm=int(getattr(boq_settings, "tie_beam_rebar_diam_mm", 16) or 16),
                num_lintels_per_floor=int(getattr(boq_settings, "num_lintels_per_floor", 4) or 4),
            )
        return generate_project_bbs_items(info, results)
    except Exception as exc:
        logger.warning("Không thể sinh danh sách BBS khi dựng bộ bản vẽ DXF: %s", exc)
        return []


def build_full_construction_dxf_doc(
    info: ProjectInfo,
    results: ProjectResults,
    boq_settings: Optional[Any] = None,
    include_bbs_sheets: bool = True,
) -> Tuple[Any, List[SheetSlot]]:
    """Dựng đối tượng ezdxf trọn bộ hồ sơ thi công KC-01 -> KC-xx sẵn sàng Publish A3."""
    info.ensure_story_layouts()
    doc = create_standard_dxf_doc()
    mgr = A3SheetManager(doc, info=info, cols_per_row=4)
    bbs_items = _collect_bbs_items(info, results, boq_settings=boq_settings)

    def _next_no() -> int:
        return len(mgr.sheets) + 1

    # 1. KC-01: Thuyết minh & Quy định kỹ thuật kết cấu chung (tm.pdf)
    draw_kc01_general_notes_sheet(doc, mgr, info, sheet_code=f"KC-{_next_no():02d}")

    # 2. KC-02: Mặt bằng Móng – Giằng móng – Đà kiềng + MC Đà kiềng (mbt1.pdf)
    _, fnd_spec = draw_foundation_plan_sheet(doc, mgr, info, results, sheet_code=f"KC-{_next_no():02d}")

    # 3. Chi tiết từng loại Móng M1, M2... (m.pdf)
    draw_foundation_detail_sheets(doc, mgr, info, results, fnd_spec=fnd_spec, start_sheet_no=_next_no())

    # 4. Mặt bằng & Mặt cắt Cột C1, C2... (c.pdf)
    draw_column_sheets(doc, mgr, info, results, bbs_items=bbs_items, start_sheet_no=_next_no())

    # 5. Mặt bằng Bố trí Dầm từng nhóm tầng (mbd.pdf)
    draw_beam_plan_sheets(doc, mgr, info, start_sheet_no=_next_no())

    # 6. Chi tiết Dầm ngang DN & Dầm dọc liên tục DD (tự ngắt dòng + MC 1-1..n-n, 1.pdf & 2.pdf)
    draw_beam_detail_sheets(doc, mgr, info, results, bbs_items=bbs_items, start_sheet_no=_next_no())

    # 7. Mặt bằng Thép Sàn tách riêng 2 tờ: Lớp Dưới (3.pdf) & Lớp Trên (s.pdf)
    draw_slab_rebar_plan_sheets(doc, mgr, info, results, start_sheet_no=_next_no())

    # 8. Chi tiết Cầu thang bộ & Dầm chiếu nghỉ DCN (tách thép góc lõm TCVN)
    draw_stair_detail_sheet(doc, mgr, info, results, sheet_code=f"KC-{_next_no():02d}")

    # 9. Chi tiết Cấu kiện phụ (Lanh tô, Bể ngầm, Hố pít Thang máy, Tường chắn Tầng hầm)
    draw_aux_structures_sheet(doc, mgr, info, results, sheet_code=f"KC-{_next_no():02d}")

    # 9b. Chi tiết Cấu tạo Phức tạp (Móng biên lệch tâm – Dầm giằng, Nối cột, Lỗ mở sàn, Vách hầm/Nút khung)
    draw_complex_details_sheet(doc, mgr, info, results, sheet_code=f"KC-{_next_no():02d}")

    # 10. Bảng Thống kê Cốt thép (BBS) & Tổng hợp Cắt cây 11.7m
    if include_bbs_sheets and bbs_items:
        draw_bbs_cad_sheets(
            doc, mgr, info, results, bbs_items=bbs_items, boq_settings=boq_settings, start_sheet_no=_next_no()
        )

    return doc, list(mgr.sheets)


def export_full_construction_dxf_bundle(
    info: ProjectInfo,
    results: ProjectResults,
    boq_settings: Optional[Any] = None,
    include_bbs_sheets: bool = True,
) -> Dict[str, Any]:
    """Xuất trọn bộ hồ sơ bản vẽ thi công .dxf kèm danh mục manifest các tờ KC-01 -> KC-xx."""
    doc, slots = build_full_construction_dxf_doc(
        info, results, boq_settings=boq_settings, include_bbs_sheets=include_bbs_sheets
    )
    buf = io.StringIO()
    doc.write(buf)
    dxf_bytes = buf.getvalue().encode("utf-8")
    manifest = [
        {
            "sheet_code": s.sheet_code,
            "sheet_title": s.sheet_title,
            "scale": "NTS" if s.scale == 1 else f"1/{s.scale}",
            "layout_name": s.layout_name,
        }
        for s in slots
    ]
    return {
        "dxf_bytes": dxf_bytes,
        "sheet_count": len(slots),
        "sheet_manifest": manifest,
    }


def export_full_construction_dxf_bytes(
    info: ProjectInfo,
    results: ProjectResults,
    boq_settings: Optional[Any] = None,
    include_bbs_sheets: bool = True,
) -> bytes:
    """Trả trực tiếp bytes file AutoCAD .dxf trọn bộ thi công KC-01 -> KC-xx (có sẵn Paper Space Layouts A3)."""
    return export_full_construction_dxf_bundle(
        info, results, boq_settings=boq_settings, include_bbs_sheets=include_bbs_sheets
    )["dxf_bytes"]
