"""Mô-đun trình bày các mục thẩm tra nâng cao (Đợt 16-21) vào Thuyết minh Word (.docx) & PDF (.pdf)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from core.boq.grouping_and_sync import GROUPING_MODE_LABELS, optimize_rebar_cutting_by_story
from core.design.structural_optimization_suite import check_beam_column_joint_dcm_actual
from core.rebar_bbs_cutting import optimize_rebar_cutting
from exporters.report_figures import render_rebar_cutting_diagram_png
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


def compute_synced_cutting_for_report(
    info: ProjectInfo,
    bbs_items: List[Any],
    boq_report: Any = None,
) -> Tuple[Dict[str, Any], str, str]:
    """Chạy đúng thuật toán cắt 11.7m khớp 100% với Phương án gom nhóm (PA1 / PA2 theo tầng / Gốc) đã chốt."""
    kpi = getattr(boq_report, "kpi", None) or {}
    g_mode = str(kpi.get("grouping_mode", "original") or "original")
    g_label = str(kpi.get("grouping_label", "") or GROUPING_MODE_LABELS.get(g_mode, g_mode))
    if g_mode == "pa2_by_story":
        story_names = [s.name for s in (info.stories or [])]
        cut_res = optimize_rebar_cutting_by_story(bbs_items, story_names)
    else:
        cut_res = optimize_rebar_cutting(bbs_items)
    return cut_res, g_mode, g_label


def collect_spacing_and_2layer_rows(results: ProjectResults, max_rows: int = 12) -> List[List[str]]:
    """Tổng hợp các dầm/cột đã kiểm tra khe hở thông thủy t0 (TCVN 5574 §10.3.1) hoặc tự tách 2 lớp tính lại h0."""
    rows: List[List[str]] = []
    for bm in (results.beam_results or []):
        bid = f"{bm.get('beam_id', '')} ({bm.get('story_name', '')})"
        sec = f"{bm.get('b_mm', 200)}×{bm.get('h_mm', 400)}"
        zones = [("Gối T", bm.get("top_left")), ("Nhịp", bm.get("bot_mid")), ("Gối P", bm.get("top_right"))]
        notes: List[str] = []
        any_2l = False
        any_fail = False
        min_t0 = 999.0
        for z_lbl, zd in zones:
            if not isinstance(zd, dict):
                continue
            sp = zd.get("spacing_check")
            if isinstance(sp, dict):
                t0 = float(sp.get("t0_mm", 999.0) or 999.0)
                min_t0 = min(min_t0, t0)
                if not bool(sp.get("ok", True)):
                    any_fail = True
            if bool(zd.get("two_layer_split")) or int(zd.get("n_layers", 1) or 1) >= 2:
                any_2l = True
                h0_e = float(zd.get("h0_eff_mm", 0.0) or 0.0)
                notes.append(f"{z_lbl}: 2 lớp (h0={h0_e:.0f}mm)")
        if any_2l or any_fail or min_t0 < 999.0:
            t0_txt = f"{min_t0:.0f} mm" if min_t0 < 999.0 else "≥ 25 mm"
            st_txt = "KHÔNG ĐẠT t0" if any_fail else ("Tách 2 lớp (ĐẠT)" if any_2l else "1 lớp (ĐẠT)")
            rows.append(["Dầm", bid, sec, t0_txt, "; ".join(notes) or "1 lớp thông thủy đạt", st_txt])
        if len(rows) >= max_rows:
            break

    for col in (results.column_results or []):
        if len(rows) >= max_rows:
            break
        sp = col.get("spacing_check")
        if isinstance(sp, dict):
            t0 = float(sp.get("t0_mm", 0.0) or 0.0)
            ok = bool(sp.get("ok", True))
            rows.append(
                [
                    "Cột",
                    f"{col.get('col_id', '')} ({col.get('story_name', '')})",
                    f"{col.get('b_mm', 200)}×{col.get('h_mm', 300)}",
                    f"{t0:.0f} mm",
                    str(col.get("rebar_label", "")),
                    "ĐẠT t0" if ok else "KHÔNG ĐẠT t0",
                ]
            )
    return rows


def append_dot16_20_word_sections(
    doc: Any,
    info: ProjectInfo,
    results: ProjectResults,
    boq_report: Any,
    cut_res: Optional[Dict[str, Any]],
    g_label: str,
) -> None:
    """Chèn mục thẩm tra Đợt 16-18 (Chống kẹt đá 2 lớp, Lõi nút DCM thực tế, Chốt PA & Hình sơ đồ cắt 11.7m) vào Word."""
    from exporters.word_report_primitives import _add_figure_png, _add_paragraph, _add_styled_table

    kpi = getattr(boq_report, "kpi", None) or {}
    sync_sig = str(kpi.get("final_sync_signature", "") or "")
    _add_paragraph(
        doc,
        f"5.3. Phương án Gom nhóm điển hình & Kiểm soát Đồng bộ Hồ sơ (Mã đồng bộ: {sync_sig or 'TCVN-SYNC'}):",
        size_pt=11,
        bold=True,
        space_before=6,
    )
    _add_paragraph(
        doc,
        f"Phương án khối lượng chốt cuối cùng đồng bộ giữa BOQ – BBS 11.7m – Bản vẽ DXF – Quản Lý Công Trường: {g_label}.",
        size_pt=10.0,
        space_after=4,
    )

    if cut_res:
        cut_png = render_rebar_cutting_diagram_png(info, cut_res, max_patterns=10)
        if cut_png:
            _add_figure_png(
                doc,
                cut_png,
                f"Hình 5. Sơ đồ tối ưu cắt thép cây 11.7m (Cutting Diagram) — {g_label}.",
                width_cm=16.0,
            )

    sp_rows = collect_spacing_and_2layer_rows(results, max_rows=10)
    if sp_rows:
        _add_paragraph(
            doc,
            "5.4. Kiểm tra khe hở thông thủy cốt thép t0 (chống kẹt đá) & tách 2 lớp tính lại h0 (TCVN 5574:2018 §10.3.1):",
            size_pt=11,
            bold=True,
            space_before=6,
        )
        _add_styled_table(
            doc,
            ["Loại", "Cấu kiện", "Tiết diện", "t0 min", "Bố trí lớp & h0 hiệu dụng", "Kết luận"],
            sp_rows,
            font_size=8.6,
        )

    dcm = check_beam_column_joint_dcm_actual(info, results)
    if dcm.get("checked") and dcm.get("rows"):
        _add_paragraph(
            doc,
            "5.5. Kiểm tra Lực cắt lõi nút khung & Cột khỏe – Dầm yếu DCM theo thép thực tế (TCVN 9386:2012):",
            size_pt=11,
            bold=True,
            space_before=6,
        )
        _add_paragraph(doc, str(dcm.get("summary", "")), size_pt=9.8, space_after=3)
        dcm_tbl = [
            [
                str(r.get("Tầng", "")),
                str(r.get("Nút đại diện", "")),
                str(r.get("ΣM_Rc / ΣM_Rb", "")),
                str(r.get("V_jhd / V_j,max (kN)", "")),
                str(r.get("Kết luận", "")),
            ]
            for r in dcm["rows"][:8]
        ]
        _add_styled_table(
            doc,
            ["Tầng", "Nút đại diện", "ΣM_Rc / ΣM_Rb (≥ 1.30)", "V_jhd / V_j,max (kN)", "Kết luận"],
            dcm_tbl,
            font_size=8.5,
        )


def append_dot16_20_pdf_sections(
    pdf: Any,
    info: ProjectInfo,
    results: ProjectResults,
    boq_report: Any,
    cut_res: Optional[Dict[str, Any]],
    g_label: str,
) -> None:
    """Chèn mục minh bạch Đợt 16-18 (Chốt PA, Hình sơ đồ cắt 11.7m, t0/2 lớp & Lõi nút DCM) vào Thuyết minh PDF."""
    kpi = getattr(boq_report, "kpi", None) or {}
    sync_sig = str(kpi.get("final_sync_signature", "") or "")
    pdf.add_paragraph(
        f"Phương án gom nhóm & đồng bộ 1 nguồn khối lượng: {g_label} (Mã đồng bộ: {sync_sig or 'TCVN-SYNC'}).",
        bold=True,
        space_after=6.0,
    )

    if cut_res:
        cut_png = render_rebar_cutting_diagram_png(info, cut_res, max_patterns=8)
        if cut_png:
            pdf.add_png_figure(
                cut_png,
                f"Hình 5. Sơ đồ tối ưu cắt thép cây 11.7m nền trắng — {g_label}.",
                max_h=340.0,
            )

    dcm = check_beam_column_joint_dcm_actual(info, results)
    if dcm.get("checked") and dcm.get("rows"):
        pdf.add_paragraph(
            "Kiểm tra Cột khỏe – Dầm yếu & Cắt lõi nút khung DCM theo thép thực tế (TCVN 9386:2012): "
            + str(dcm.get("summary", "")),
            bold=False,
            space_after=4.0,
        )
        dcm_rows = [
            [
                str(r.get("Tầng", "")),
                str(r.get("Nút đại diện", "")),
                str(r.get("ΣM_Rc / ΣM_Rb", "")),
                str(r.get("V_jhd / V_j,max (kN)", "")),
                str(r.get("Kết luận", "")),
            ]
            for r in dcm["rows"][:6]
        ]
        pdf.add_table(
            headers=["Tầng", "Nút khung", "ΣM_Rc / ΣM_Rb", "V_jhd / V_j,max", "Kết luận"],
            rows=dcm_rows,
            col_ratios=[1.3, 1.8, 3.0, 2.2, 1.7],
        )
