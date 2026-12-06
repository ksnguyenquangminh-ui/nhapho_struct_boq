"""Xuất Thuyết minh tính toán kết cấu & Hồ sơ Thẩm tra FEM ra file Word (.docx) (Facade tương thích ngược)."""

from __future__ import annotations

import io
from core.analysis.fem_audit_report import build_comprehensive_analysis_memo, build_joint_hand_check, build_members_audit_rows, build_nodes_audit_rows
from core.analysis.verification import pick_wind_audit_combo, run_solver_benchmarks, verify_beam_statics, verify_global_equilibrium_all_combos, verify_story_shear_equilibrium
from core.boq.boq_aggregator import BOQReport
from core.loads.dead_live_load import get_default_finishing_layers
from core.qa_qc_gatekeeper import evaluate_project_qa_qc
from datetime import datetime
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, RGBColor
from models.project_model import ProjectInfo, get_story_scope_note, resolve_effective_building_grade
from models.result_model import ProjectResults
import logging
from exporters.report_figures import (render_beam_elevation_png, render_column_nm_png, render_frame_moment_envelope_png, render_structural_plan_png)
from exporters.word_report_chapters import (_append_chapter_3, _append_chapters_1_2, _append_chapters_4_5)
from exporters.word_report_primitives import (_add_chapter_heading, _add_figure_png, _add_memo_block, _add_paragraph, _add_styled_table, _clean_memo_to_plain_lines, _replace_latex_frac, _replace_latex_sqrt, _set_run_font)

logger = logging.getLogger(__name__)

__all__ = [
    "_set_run_font",
    "_add_paragraph",
    "_replace_latex_frac",
    "_replace_latex_sqrt",
    "_clean_memo_to_plain_lines",
    "_add_memo_block",
    "_add_figure_png",
    "_add_chapter_heading",
    "_add_styled_table",
    "export_report_to_word_bytes",
    "export_analysis_audit_word_bytes",
]


def export_report_to_word_bytes(
    info: ProjectInfo,
    results: ProjectResults,
    boq_report: BOQReport | None = None,
    frame_bundle=None,
    finishing_layers=None,
    building_analysis=None,
    k_col_eccentricity: float = 1.25,
    boq_settings=None,
    warnings_out: list[str] | None = None,
) -> bytes:
    """Xuất Thuyết minh tính toán kết cấu đầy đủ (đồng bộ tải ô sàn, cầu thang, gió Gf 2 phương, FEM Audit & BOQ) sang .docx."""
    effective_layers = finishing_layers if finishing_layers is not None else get_default_finishing_layers()
    doc = Document()

    def _record_export_warning(section_label: str, exc: Exception) -> None:
        msg = f"Thiếu mục '{section_label}' khi xuất Word (.docx): {exc}"
        logger.warning(msg, exc_info=True)
        if warnings_out is not None:
            warnings_out.append(msg)
        _add_paragraph(
            doc,
            f"[Cảnh báo xuất hồ sơ] Không thể dựng {section_label} ({exc}). Vui lòng kiểm tra dữ liệu đầu vào trước khi phát hành.",
            size_pt=9.0,
            italic=True,
        )

    for sec in doc.sections:
        sec.page_width = Cm(21.0)
        sec.page_height = Cm(29.7)
        sec.top_margin = Cm(2.0)
        sec.bottom_margin = Cm(2.0)
        sec.left_margin = Cm(2.5)
        sec.right_margin = Cm(1.8)

    _add_paragraph(
        doc,
        "THUYẾT MINH TÍNH TOÁN KẾT CẤU & BÓC TÁCH KHỐI LƯỢNG",
        size_pt=16,
        bold=True,
        align=WD_ALIGN_PARAGRAPH.CENTER,
        space_before=6,
        space_after=4,
        color=RGBColor(0x1F, 0x4E, 0x78),
    )
    _add_paragraph(
        doc,
        f"CÔNG TRÌNH: {info.project_name.upper()}",
        size_pt=13,
        bold=True,
        align=WD_ALIGN_PARAGRAPH.CENTER,
        space_after=10,
    )

    sw = info.stairwell
    sw_desc = (
        f"Ô ({info.grid.x_labels[sw.bay_ix]}–{info.grid.x_labels[sw.bay_ix + 1]})×"
        f"({info.grid.y_labels[sw.bay_iy]}–{info.grid.y_labels[sw.bay_iy + 1]}), "
        f"phương vế {sw.span_direction}, bản dày {sw.waist_mm} mm ({sw.num_steps} bậc)"
        if sw.enabled
        else "Chưa định vị ô cầu thang riêng trên mặt bằng"
    )

    meta_table_rows = [
        ("Tên công trình", info.project_name),
        ("Địa điểm xây dựng", info.location),
        ("Chủ đầu tư", info.client_name or "(Chưa khai báo)"),
        ("Kỹ sư thực hiện", info.engineer_name or "(Chưa khai báo)"),
        (
            "Quy mô & Cấp công trình",
            f"{info.num_stories} tầng | Tổng chiều cao H = {info.total_height_m} m | "
            f"{resolve_effective_building_grade(info)} (TT 34/2026/TT-BXD)",
        ),
        (
            "Kích thước mặt bằng",
            f"Rộng {info.grid.total_width_m} m × Dài {info.grid.total_length_m} m "
            f"(Diện tích XD = {info.grid.footprint_area_m2} m²; Tổng sàn = {info.total_floor_area_m2} m²)",
        ),
        ("Định vị Cầu thang bộ", sw_desc),
        (
            "Địa chất & Giải pháp móng",
            (
                f"{info.soil.foundation_type} (Df_eff = {info.get_effective_foundation_embedment_m():.2f} m; {info.get_sub_column_role_labels()['col_label']} = {info.get_sub_column_role_labels()['height_m']:.2f} m) | "
                if (hasattr(info, "get_sub_column_role_labels") and info.get_sub_column_role_labels().get("is_basement"))
                else f"{info.soil.foundation_type} (Df = {info.soil.foundation_depth_m} m; Cổ móng = {float(getattr(info.soil, 'foundation_neck_height_m', 1.0) or 0.0):.2f} m) | "
            )
            + (
                f"Cọc {info.soil.pile_section_mm}×{info.soil.pile_section_mm}, P_tk = {info.soil.pile_capacity_kN:.0f} kN"
                if info.soil.foundation_type == "Móng cọc ép"
                else f"Cường độ nền R = {info.soil.soil_bearing_R0_kPa:.0f} kPa"
            )
            + (
                " [Hồ sơ địa chất chi tiết]"
                if getattr(info.soil, "soil_input_mode", "quick_tcvn") == "geotech_report"
                else " [Chọn nhanh TCVN 9362]"
            ),
        ),
        (
            "Tham số tải trọng & Gió",
            f"Vùng gió {info.wind_zone} (Địa hình {info.terrain_category}, Gf = {info.wind_gf:.2f}, chắn mái {info.parapet_height_m:.1f} m) | "
            f"Che chắn hông X: {getattr(info, 'wind_side_exposure', 'Độc lập (không che chắn)')}"
            + (f" (nhà bên {float(getattr(info, 'wind_neighbor_height_m', 0.0) or 0.0):.1f} m)" if float(getattr(info, 'wind_neighbor_height_m', 0.0) or 0.0) > 1e-4 and getattr(info, 'wind_side_exposure', '') != 'Độc lập (không che chắn)' else "")
            + f" | Giảm HT ψ_n: {'Bật' if info.use_live_load_reduction else 'Tắt'}",
        ),
        ("Ngày xuất hồ sơ", datetime.now().strftime("%d/%m/%Y %H:%M")),
    ]
    _add_styled_table(doc, ["Thông số", "Nội dung chi tiết"], meta_table_rows, font_size=10.2)

    # Bảng Quy mô chiều cao tầng & Cổ móng (chuẩn Tầng 1..N)
    _sub_role_wre = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"is_basement": False, "col_label": "Cổ móng", "height_m": 1.0}
    _neck_h_doc = float(_sub_role_wre["height_m"]) if _sub_role_wre.get("is_basement") else max(0.0, float(getattr(info.soil, "foundation_neck_height_m", 1.0) or 0.0))
    _first_st = info.stories[0].name if info.stories else "Tầng 1"
    _st_scale_rows = []
    if _neck_h_doc > 1e-4:
        _st_scale_rows.append(
            [
                _sub_role_wre["col_label"],
                f"{_neck_h_doc:.2f}",
                f"{'Đáy hầm' if _sub_role_wre.get('is_basement') else 'Móng'} → {_first_st}",
                f"-{_neck_h_doc:.2f} → ±0.00",
                "Ngầm (đưa vào FEM & BOQ; không tính gió)",
            ]
        )
    _elev_acc = 0.0
    for _si, _st in enumerate(info.stories):
        _elev_acc = round(_elev_acc + float(_st.height_m), 2)
        _st_scale_rows.append(
            [
                _st.name,
                f"{_st.height_m:.2f}",
                get_story_scope_note(info.stories, _si),
                f"+{_elev_acc:.2f}",
                f"{_st.usage}",
            ]
        )
    if info.stories:
        _st_scale_rows.append(
            [
                "Tầng Mái",
                "—",
                "Đỉnh công trình (Dầm–Sàn mái)",
                f"+{_elev_acc:.2f}",
                f"{info.stories[-1].usage} (Dầm & Sàn Tầng Mái)",
            ]
        )
    if _st_scale_rows:
        _add_paragraph(doc, f"Bảng 0.1. Quy mô chiều cao {_sub_role_wre['col_label']} & các tầng công trình:", size_pt=10.5, bold=True, space_before=6)
        _add_styled_table(
            doc,
            ["Tên tầng", "Chiều cao (m)", "Ghi chú phạm vi", "Cao độ đỉnh (m)", "Công năng / Ghi chú"],
            _st_scale_rows,
            font_size=9.0,
        )

    # Bảng 0.2: Phiếu Kiểm soát Chất lượng Hồ sơ (QA/QC — 8 tiêu chí TCVN)
    _qa_doc = evaluate_project_qa_qc(
        info=info,
        results=results,
        full_res=building_analysis,
        stale_parts=[],
        finishing_layers=effective_layers,
        boq_settings=boq_settings,
    )
    _add_paragraph(
        doc,
        f"Bảng 0.2. Phiếu Kiểm soát Chất lượng Hồ sơ (QA/QC — 8 tiêu chí TCVN): {_qa_doc['summary_badge'].replace('✅ ', '').replace('⚠️ ', '').replace('❌ ', '')}",
        size_pt=10.5,
        bold=True,
        space_before=6,
    )
    _qa_rows = [
        [
            c["code"],
            c["criterion"],
            c["status_label"].replace("✅ ", "").replace("⚠️ ", "").replace("❌ ", "").replace("⚪ ", ""),
            c["detail"],
        ]
        for c in _qa_doc["checks"]
    ]
    _add_styled_table(
        doc,
        ["Mã", "Tiêu chí kiểm soát thẩm tra", "Trạng thái", "Kết quả đối chiếu"],
        _qa_rows,
        font_size=8.6,
    )

    _append_chapters_1_2(
        doc=doc,
        info=info,
        effective_layers=effective_layers,
        k_col_eccentricity=k_col_eccentricity,
        _record_export_warning=_record_export_warning,
        render_plan_fn=render_structural_plan_png,
        building_analysis=building_analysis,
    )
    _append_chapter_3(
        doc=doc,
        info=info,
        results=results,
        frame_bundle=frame_bundle,
        building_analysis=building_analysis,
        _record_export_warning=_record_export_warning,
        render_frame_fn=render_frame_moment_envelope_png,
        render_beam_fn=render_beam_elevation_png,
        render_col_fn=render_column_nm_png,
    )
    from exporters.word_report_advanced import append_advanced_mechanics_word_section
    from exporters.word_report_complex_details import append_complex_detailing_word_section

    append_advanced_mechanics_word_section(doc, info, building_analysis, _add_paragraph, _add_styled_table)
    append_complex_detailing_word_section(doc, info, results, _add_paragraph, _add_styled_table)
    _append_chapters_4_5(
        doc=doc,
        info=info,
        results=results,
        boq_report=boq_report,
        boq_settings=boq_settings,
        _record_export_warning=_record_export_warning,
    )

    from core.technical_scope import TECHNICAL_SCOPE_DISCLAIMER_PLAIN

    _add_paragraph(
        doc,
        TECHNICAL_SCOPE_DISCLAIMER_PLAIN,
        size_pt=8.5,
        italic=True,
        space_before=8,
        space_after=4,
    )
    _add_paragraph(
        doc,
        f"\n{info.location}, ngày {datetime.now().strftime('%d')} tháng {datetime.now().strftime('%m')} năm {datetime.now().strftime('%Y')}\n"
        f"NGƯỜI LẬP THUYẾT MINH\n\n\n{info.engineer_name or '(Ký và ghi rõ họ tên)'}",
        size_pt=11,
        bold=True,
        align=WD_ALIGN_PARAGRAPH.RIGHT,
        space_before=14,
    )

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def export_analysis_audit_word_bytes(
    info: ProjectInfo,
    bundle,
    full_building=None,
    combo_code: str = "ULS-1",
    beam_id: str | None = None,
    col_id: str | None = None,
    col_combo_code: str | None = None,
) -> bytes:
    """Xuất riêng Hồ sơ Thuyết minh & Kiểm chứng Phân tích Nội lực chuẩn Thẩm tra (.docx) cho đơn vị thẩm tra."""
    doc = Document()
    for sec in doc.sections:
        sec.page_width = Cm(21.0)
        sec.page_height = Cm(29.7)
        sec.top_margin = Cm(2.0)
        sec.bottom_margin = Cm(2.0)
        sec.left_margin = Cm(2.2)
        sec.right_margin = Cm(1.6)

    use_combo = combo_code if combo_code in bundle.combo_solutions else next(iter(bundle.combo_solutions.keys()), "")
    wind_c = pick_wind_audit_combo(bundle)

    _add_paragraph(
        doc,
        "THUYẾT MINH PHÂN TÍCH NỘI LỰC & HỒ SƠ KIỂM CHỨNG FEM 2D (CHUẨN THẨM TRA)",
        size_pt=14.5,
        bold=True,
        align=WD_ALIGN_PARAGRAPH.CENTER,
        space_before=4,
        space_after=4,
        color=RGBColor(0x1F, 0x4E, 0x78),
    )
    _add_paragraph(
        doc,
        f"Công trình: {info.project_name} | {getattr(bundle, 'frame_title', 'Khung phẳng 2D')} | Tổ hợp kiểm chứng chính: {use_combo}",
        size_pt=10.5,
        italic=True,
        align=WD_ALIGN_PARAGRAPH.CENTER,
        space_after=8,
    )

    # Phan 1: Toan bo thuyet minh ly thuyet, cong thuc, thay so tinh tay Dam/Cot/Nut & ket luan 6 lop
    _add_memo_block(
        doc,
        build_comprehensive_analysis_memo(
            info=info,
            bundle=bundle,
            full_building=full_building,
            combo_code=use_combo,
            beam_id=beam_id,
            col_id=col_id,
            col_combo_code=col_combo_code,
        ),
    )

    # Phan 2: Cac bang minh bach dau vao & dau ra FEM day du
    if use_combo:
        _add_chapter_heading(doc, f"PHỤ LỤC A. BẢNG MINH BẠCH ĐẦU VÀO, CHUYỂN VỊ & NỘI LỰC PHẦN TỬ ({use_combo})")
        n_rows = build_nodes_audit_rows(bundle, use_combo)
        if n_rows:
            _add_paragraph(doc, f"Bảng A.1. Tọa độ Nút, Liên kết, Tải nút, Chuyển vị giải ra & Phản lực gối ({use_combo}):", size_pt=10.5, bold=True)
            _add_styled_table(
                doc,
                ["Nút", "(x,y) m", "Liên kết", "Tải nút (Fx/Fy/Mz)", "ux (mm)", "uy (mm)", "θz (mrad)", "Phản lực (Rx/Ry/Mz)"],
                [
                    [
                        r["Nút"],
                        f"({r['x (m)']:.2f}, {r['y (m)']:.2f})",
                        r["Liên kết"],
                        f"{r['Fx tải (kN)']:.1f}/{r['Fy tải (kN)']:.1f}/{r['Mz tải (kNm)']:.1f}",
                        f"{r['ux (mm)']:+.3f}",
                        f"{r['uy (mm)']:+.3f}",
                        f"{r['θz (mrad)']:+.4f}",
                        f"{r['Rx gối (kN)']:.1f}/{r['Ry gối (kN)']:.1f}/{r['Mz gối (kNm)']:.1f}"
                        if r["Liên kết"] != "Tự do (3 DOF)"
                        else "—",
                    ]
                    for r in n_rows
                ],
                font_size=7.8,
            )

        m_rows = build_members_audit_rows(bundle, use_combo)
        if m_rows:
            _add_paragraph(doc, f"Bảng A.2. Phần tử Dầm–Cột, Đặc trưng độ cứng, Tải w, Lực ngàm & Nội lực ({use_combo}):", size_pt=10.5, bold=True, space_before=6)
            _add_styled_table(
                doc,
                ["Phần tử", "Nút", "L(m)", "b×h", "I(cm⁴)", "EI(kN·m²)", "w(kN/m)", "V₀/M₀", "N_i", "V_i/V_j", "M_i/M⁺/M_j"],
                [
                    [
                        r["Phần tử"],
                        r["Nút i → j"],
                        f"{r['L (m)']:.2f}",
                        r["b×h (mm)"],
                        f"{r['I (cm⁴)']:.0f}",
                        f"{r['EI (kN·m²)']:.0f}",
                        f"{r['w (kN/m)']:.2f}",
                        f"{r['V₀=wL/2']:.1f}/{r['M₀=wL²/12']:.1f}",
                        f"{r['N_i (kN)']:.1f}",
                        f"{r['V_i (kN)']:.1f}/{r['V_j (kN)']:.1f}",
                        f"{r['M_i (kNm)']:.1f}/{r['M⁺_max (kNm)']:.1f}/{r['M_j (kNm)']:.1f}",
                    ]
                    for r in m_rows
                ],
                font_size=7.4,
            )

        j_hc = build_joint_hand_check(bundle, use_combo)
        if j_hc.get("rows"):
            _add_paragraph(doc, f"Bảng A.3. Chi tiết cân bằng lực & mô men tại nút `{j_hc['node_label']}` ({use_combo}):", size_pt=10.5, bold=True, space_before=6)
            _add_styled_table(
                doc,
                ["Phần tử quy tụ", "Loại", "Fx (kN)", "Fy (kN)", "Mz (kN·m)"],
                [
                    [
                        r["Phần tử quy tụ"],
                        r["Loại"],
                        f"{r['Fx từ nút lên thanh (kN)']:+.3f}",
                        f"{r['Fy từ nút lên thanh (kN)']:+.3f}",
                        f"{r['Mz từ nút lên thanh (kNm)']:+.3f}",
                    ]
                    for r in j_hc["rows"]
                ]
                + [
                    ["TỔNG HỢP LỰC THANH (Σ)", "—", f"{j_hc['sums'][0]:+.3f}", f"{j_hc['sums'][1]:+.3f}", f"{j_hc['sums'][2]:+.3f}"],
                    ["TẢI TRỌNG NÚT NGOÀI (F_tải)", "—", f"{j_hc['ext'][0]:+.3f}", f"{j_hc['ext'][1]:+.3f}", f"{j_hc['ext'][2]:+.3f}"],
                ],
                font_size=8.5,
            )

    # Phan 3: Cac bang kiem chung doc lap 6 lop
    _add_chapter_heading(doc, "PHỤ LỤC B. KẾT QUẢ KIỂM CHỨNG ĐỘC LẬP 6 LỚP (AUDIT)")
    benches = run_solver_benchmarks()
    _add_styled_table(
        doc,
        ["Mã", "Bài toán giải tích chuẩn", "Đại lượng", "Công thức", "Lý thuyết", "FEM 2D", "Sai số (%)", "KL"],
        [
            [c.code, c.case_name, c.metric_name, c.formula_ref, f"{c.theory_val:.4f}", f"{c.fem_val:.4f}", f"{c.rel_err_pct:.4f}%", "ĐẠT" if c.ok else "LỆCH"]
            for c in benches
        ],
        font_size=7.8,
    )

    eqs = verify_global_equilibrium_all_combos(bundle)
    if eqs:
        _add_paragraph(doc, f"Cân bằng tĩnh học tổng thể ({len(eqs)} tổ hợp TTGH1):", size_pt=10.5, bold=True, space_before=6)
        _add_styled_table(
            doc,
            ["Tổ hợp", "ΣFx tải", "ΣRx gối", "ΔFx", "ΣFy xuống", "ΣRy lên", "ΔFy", "ΔMo", "KL"],
            [
                [c.combo_code, f"{c.applied_Fx_kN:.2f}", f"{c.reaction_Rx_kN:.2f}", f"{c.err_Fx_kN:.3f}", f"{c.applied_Fy_down_kN:.2f}", f"{c.reaction_Ry_up_kN:.2f}", f"{c.err_Fy_kN:.3f}", f"{c.err_MO_kNm:.2f}", "ĐẠT" if c.ok else "LỖI"]
                for c in eqs
            ],
            font_size=8.2,
        )

    if use_combo:
        b_chks = verify_beam_statics(bundle, use_combo)
        if b_chks:
            _add_paragraph(doc, f"Kiểm chứng tĩnh học từng nhịp dầm ({use_combo}):", size_pt=10.5, bold=True, space_before=6)
            _add_styled_table(
                doc,
                ["Dầm", "Tầng", "w (kN/m)", "M₀ FEM", "wL²/8", "ΔM", "ΔV / wL", "KL"],
                [
                    [b.beam_id, b.story_name, f"{b.w_kN_m:.2f}", f"{b.M0_fem_kNm:.2f}", f"{b.M0_theory_kNm:.2f}", f"{b.err_M_kNm:.3f}", f"{b.dV_fem_kN:.1f}/{b.dV_theory_kN:.1f}", "KHỚP" if b.ok else "LỆCH"]
                    for b in b_chks
                ],
                font_size=8.2,
            )

    if wind_c in bundle.combo_solutions:
        sh_chks = verify_story_shear_equilibrium(bundle, wind_c)
        if sh_chks:
            _add_paragraph(doc, f"Cân bằng lực cắt gió từng tầng ({wind_c}):", size_pt=10.5, bold=True, space_before=6)
            _add_styled_table(
                doc,
                ["Tầng", "Cao độ", "ΣF gió trên tầng (kN)", "ΣV cột (kN)", "ΔV (kN)", "KL"],
                [[s.story_name, f"+{s.elevation_top_m:.2f}m", f"{s.sum_wind_above_kN:.2f}", f"{s.sum_col_V_kN:.2f}", f"{s.err_V_kN:.2f}", "KHỚP" if s.ok else "LỆCH"] for s in sh_chks],
                font_size=8.2,
            )

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
