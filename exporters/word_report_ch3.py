"""Xuất Chương 3 (Phân tích Nội lực FEM & Thiết kế Cốt thép chi tiết) Thuyết minh Word."""

from __future__ import annotations

from config.materials import calc_alpha_R, calc_xi_R, get_concrete, get_rebar
from config.standards_registry import get_project_standards_registry
from core.analysis.fem_audit_report import build_members_audit_rows, build_nodes_audit_rows
from core.analysis.load_transfer import build_full_load_transfer_report
from core.analysis.verification import pick_wind_audit_combo, run_solver_benchmarks, verify_beam_statics, verify_global_equilibrium_all_combos, verify_joint_equilibrium, verify_story_axial_equilibrium, verify_story_shear_equilibrium
from core.design.advanced_tcvn_checks import check_beam_end_anchorage_tcvn5574
from core.design.foundation_settlement_eccentric import calc_foundation_settlement_tcvn9362, design_eccentric_footing_and_strap_beam, infer_default_edge_eccentricity_m
from core.design.preliminary_sizing import calc_preliminary_sizing
from core.loads.wind_load import calc_wind_loads_by_story
from core.rebar_bbs_cutting import optimize_rebar_cutting
from core.rebar_bbs_generator import generate_project_bbs_items
from utils.calc_notes import build_aux_calc_memo, build_beam_calc_memo, build_column_calc_memo, build_column_k_factor_memo, build_foundation_calc_memo, build_frame_calc_memo, build_load_calc_memo, build_load_transfer_memo, build_preliminary_glossary_memo, build_slab_calc_memo, build_stair_calc_memo
from typing import Any, Callable
from docx import Document
from core.boq.boq_aggregator import BOQReport
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from exporters.word_report_primitives import (_add_chapter_heading, _add_figure_png, _add_memo_block, _add_paragraph, _add_styled_table)


def _append_chapter_3(
    doc: Document,
    info: ProjectInfo,
    results: ProjectResults,
    frame_bundle: Any,
    building_analysis: Any,
    _record_export_warning: Callable[[str, Exception], None],
    render_frame_fn: Callable[[Any], bytes | None],
    render_beam_fn: Callable[[ProjectInfo, Any], bytes | None],
    render_col_fn: Callable[[ProjectInfo, Any], bytes | None],
) -> None:
    """Dựng Chương 3 (Phân tích khung, Kiểm chứng FEM & Thiết kế cốt thép phần thân, cổ móng, đà kiềng)."""
    # --- CHƯƠNG 3: PHÂN TÍCH KHUNG & THIẾT KẾ PHẦN THÂN ---
    _add_chapter_heading(doc, "CHƯƠNG 3. PHÂN TÍCH KHUNG & THIẾT KẾ CỐT THÉP PHẦN THÂN")

    _all_rebar_recs = (
        list(results.slab_results)
        + list(results.beam_results)
        + list(results.column_results)
        + list(results.foundation_results)
        + list(results.stair_results)
    )
    _custom_recs = [x for x in _all_rebar_recs if str(x.get("rebar_source", "")).startswith("✍️")]
    if _custom_recs:
        _n_custom_ok = sum(1 for x in _custom_recs if str(x.get("overall_status", "")).upper() == "ĐẠT")
        _add_paragraph(
            doc,
            f"Ghi chú phương án cốt thép: Có {len(_custom_recs)} cấu kiện được kỹ sư tự chọn cốt thép và chạy bài toán "
            f"kiểm tra lại theo TCVN 5574:2018 ({_n_custom_ok}/{len(_custom_recs)} cấu kiện ĐẠT); các cấu kiện còn lại "
            f"sử dụng phương án tự tính mặc định của hệ thống. Bảng BOQ và thống kê số hiệu thép (BBS) được tổng hợp "
            f"theo đúng phương án hiệu lực này.",
            size_pt=10.2,
            italic=True,
            space_after=4,
        )

    if building_analysis is not None:
        _add_paragraph(doc, "3.0a. Tổng hợp Phân tích Toàn công trình (2 phương X–Y) & Kiểm soát chuyển vị", size_pt=11.5, bold=True)
        cnt = building_analysis.summary_counts
        drift_lim = building_analysis.drift_limit_mm
        drift_x_ok = "ĐẠT" if building_analysis.max_drift_x_mm <= drift_lim else "KHÔNG ĐẠT"
        drift_y_ok = "ĐẠT" if building_analysis.max_drift_y_mm <= drift_lim else "KHÔNG ĐẠT"
        sync_ok = "KHỚP" if building_analysis.lt_vs_fem_diff_pct <= 1.0 else "CẦN KIỂM TRA"

        bldg_rows = [
            ("Số lượng khung giải FEM", f"{cnt.get('n_frames_x', 0)} khung ngang X + {cnt.get('n_frames_y', 0)} khung dọc Y"),
            (
                "Tổng cấu kiện dầm đang bật",
                f"{cnt.get('n_main_beams', 0)} Dầm chính (DC) • {cnt.get('n_long_beams', 0)} Dầm dọc (DD) • {cnt.get('n_sec_beams', 0)} Dầm phụ (DP)",
            ),
            (
                "Tổng đoạn cột toàn nhà",
                f"{cnt.get('n_columns', 0)} đoạn cột ({cnt.get('n_unique_col_sections', 1)} loại tiết diện theo tầng)",
            ),
            (
                "Chuyển vị đỉnh gió SLS — Phương X",
                f"Δ_X = {building_analysis.max_drift_x_mm:.2f} mm / [H/500] = {drift_lim:.2f} mm → {drift_x_ok}",
            ),
            (
                "Chuyển vị đỉnh gió SLS — Phương Y",
                f"Δ_Y = {building_analysis.max_drift_y_mm:.2f} mm / [H/500] = {drift_lim:.2f} mm → {drift_y_ok}",
            ),
            (
                "Đối chiếu tổng tải chân cột Tab 2 ↔ FEM (ULS-1)",
                f"Tab 2: {building_analysis.total_lt_base_N_des_kN:,.1f} kN | "
                f"FEM X: {building_analysis.total_fem_base_N_uls1_x_kN:,.1f} kN | "
                f"FEM Y: {building_analysis.total_fem_base_N_uls1_y_kN:,.1f} kN "
                f"(Δ = {building_analysis.lt_vs_fem_diff_pct:.2f}% → {sync_ok})",
            ),
        ]
        _nk_cnt = int(cnt.get("n_neck_columns", 0) or 0)
        _dk_cnt = int(cnt.get("n_tie_beams", 0) or 0)
        _sub_role_wrc = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"col_label": "Cổ móng", "code_prefix": "CM", "height_sym": "H_cổ", "plinth_label": "Đà kiềng"}
        _nk_h_ba = float(getattr(building_analysis, "foundation_neck_height_m", 0.0) or 0.0)
        if _nk_cnt > 0 or _dk_cnt > 0:
            bldg_rows.insert(
                3,
                (
                    f"Hệ {_sub_role_wrc['col_label']} & {_sub_role_wrc['plinth_label']} (FEM ngầm)",
                    f"{_nk_cnt} đốt {_sub_role_wrc['col_label']} ({_sub_role_wrc['height_sym']} = {_nk_h_ba:.2f} m) • {_dk_cnt} đoạn {_sub_role_wrc['plinth_label']} tại cốt ±0.00",
                ),
            )
        _add_styled_table(doc, ["Chỉ tiêu tổng hợp toàn nhà", "Kết quả phân tích & đối chiếu TCVN"], bldg_rows, font_size=9.2)

        # Bảng 3.0b: Kiểm tra Chuyển vị ngang đỉnh (H/500) & Độ lệch tầng (h_i/300)
        _dr_x = list(getattr(building_analysis, "story_drift_x", []) or [])
        _dr_y = list(getattr(building_analysis, "story_drift_y", []) or [])
        if _dr_x or _dr_y:
            _add_paragraph(
                doc,
                f"Bảng 3.0b. Kiểm tra Chuyển vị ngang đỉnh (H/500 = {drift_lim:.1f} mm) & Độ lệch tầng (hᵢ/300 — SLS-WIND, độ cứng đã nứt 0.5·Eb dầm / 0.7·Eb cột):",
                size_pt=10.5,
                bold=True,
                space_before=5,
            )
            _dr_rows = []
            _n_dr = max(len(_dr_x), len(_dr_y))
            for _di in range(_n_dr):
                dx = _dr_x[_di] if _di < len(_dr_x) else None
                dy = _dr_y[_di] if _di < len(_dr_y) else None
                ref_d = dx or dy
                _ok_pair = (dx.ok if dx else True) and (dy.ok if dy else True)
                _dr_rows.append(
                    [
                        ref_d.story_name,
                        f"+{ref_d.elevation_m:.2f}",
                        f"{dx.ux_top_mm:.2f}" if dx else "-",
                        f"{dx.delta_ux_mm:.2f}" if dx else "-",
                        f"{dy.ux_top_mm:.2f}" if dy else "-",
                        f"{dy.delta_ux_mm:.2f}" if dy else "-",
                        f"{ref_d.limit_mm:.2f}",
                        "ĐẠT" if _ok_pair else "KHÔNG ĐẠT",
                    ]
                )
            _add_styled_table(
                doc,
                ["Tầng", "Cao độ (m)", "uₓ X (mm)", "Δuᵢ X (mm)", "uₓ Y (mm)", "Δuᵢ Y (mm)", "[hᵢ/300] (mm)", "KL"],
                _dr_rows,
                font_size=8.6,
            )

        # Bảng 3.0c: Nội lực Bao Cổ móng (CM-...) & Hệ Đà kiềng (DK-...)
        _nk_envs = list(getattr(building_analysis, "all_neck_column_envelopes", []) or [])
        _dk_envs = list(getattr(building_analysis, "all_tie_beam_envelopes", []) or [])
        if _nk_envs:
            _add_paragraph(
                doc,
                f"Bảng 3.0c. Nội lực Bao đốt cột {_sub_role_wrc['col_label']} ({_sub_role_wrc['code_prefix']}-... — Móng → {info.stories[0].name if info.stories else 'Tầng 1'}):",
                size_pt=10.5,
                bold=True,
                space_before=5,
            )
            _nk_rows = [
                [
                    c.member_id,
                    c.axis_label,
                    f"{c.b_mm}×{c.h_mm}",
                    f"{c.height_m:.2f}",
                    f"{c.N_max_kN:.1f}",
                    f"{c.Mx_max_kNm:.2f}",
                    f"{c.My_max_kNm:.2f}",
                    f"{c.V_max_kN:.1f}",
                    c.governing_combo,
                ]
                for c in _nk_envs
            ]
            _add_styled_table(
                doc,
                ["Ký hiệu", "Trục", "b×h", f"{_sub_role_wrc.get('height_sym', 'H_hầm' if _sub_role_wrc.get('is_basement') else 'H_cổ')} (m)", "N_max (kN)", "Mx (kNm)", "My (kNm)", "V_max (kN)", "Tổ hợp"],
                _nk_rows,
                font_size=8.4,
            )
        if _dk_envs:
            _add_paragraph(
                doc,
                f"Bảng 3.0d. Nội lực Bao Hệ {_sub_role_wrc.get('plinth_label', 'Đà kiềng')} tại cốt ±0.00 (DK-...):",
                size_pt=10.5,
                bold=True,
                space_before=5,
            )
            _dk_rows = [
                [
                    b.member_id,
                    b.axis_label,
                    f"{b.span_m:.2f}",
                    f"{b.b_mm}×{b.h_mm}",
                    f"{b.M_left_neg_kNm:.2f}",
                    f"{b.M_mid_pos_kNm:.2f}",
                    f"{b.M_right_neg_kNm:.2f}",
                    f"{b.V_max_kN:.1f}",
                    b.governing_combo,
                ]
                for b in _dk_envs
            ]
            _add_styled_table(
                doc,
                ["Ký hiệu", "Trục", "L (m)", "b×h", "M⁻ trái", "M⁺ nhịp", "M⁻ phải", "V_max (kN)", "Tổ hợp"],
                _dk_rows,
                font_size=8.4,
            )

    audit_bundle = frame_bundle
    if audit_bundle is None and building_analysis is not None and getattr(building_analysis, "frame_bundles", None):
        audit_bundle = next(iter(building_analysis.frame_bundles.values()))

    if audit_bundle is not None:
        _an_mode_w = str(getattr(building_analysis, "analysis_mode", "2d") or "2d").lower() if building_analysis is not None else "2d"
        _is_3d_w = ("3d" in _an_mode_w) or bool(getattr(building_analysis, "space_frame_model", None))
        _sub_r_30 = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"col_label": "Cổ móng", "plinth_label": "Đà kiềng"}
        _ev_core_txt = (
            ", lõi vách thang máy BTCT (vach_btct)"
            if (getattr(info, "elevator", None) is not None and info.elevator.enabled and str(getattr(info.elevator, "shaft_type", "") or "") == "vach_btct")
            else ""
        )
        _add_paragraph(
            doc,
            (
                "3.0. Mô hình, Kết quả & Bằng chứng Kiểm chứng Khung không gian 3D / Khung phẳng (FEM)"
                if _is_3d_w
                else "3.0. Mô hình, Kết quả & Bằng chứng Kiểm chứng Khung phẳng 2D (FEM)"
            ),
            size_pt=11.5,
            bold=True,
            space_before=4,
        )
        _add_paragraph(
            doc,
            (
                f"Nguồn nội lực phân tích: Hệ thống sử dụng bộ giải FEM Khung không gian 3D (6 bậc tự do/nút, sàn cứng Rigid Diaphragm, "
                f"đốt {_sub_r_30['col_label']}, hệ {_sub_r_30['plinth_label']}{_ev_core_txt}) kết hợp đối chiếu cân bằng khung phẳng 2D."
                if _is_3d_w
                else f"Phạm vi áp dụng mô hình tính toán: Hệ thống sử dụng phương pháp phần tử hữu hạn (FEM) khung phẳng 2D tách độc lập 2 phương X–Y "
                f"(kết hợp dầm phụ DP, đốt {_sub_r_30['col_label']} và hệ {_sub_r_30['plinth_label']}{_ev_core_txt})."
            ),
            size_pt=9.5,
            italic=True,
        )
        _add_memo_block(doc, build_frame_calc_memo(info, audit_bundle, full_building=building_analysis))
        if _is_3d_w and building_analysis is not None and getattr(building_analysis, "space_frame_model", None):
            try:
                from core.analysis.space_frame_audit_report import append_space_frame_3d_word_section
                append_space_frame_3d_word_section(doc, info, building_analysis, _add_paragraph, _add_memo_block, _add_styled_table)
            except Exception as exc:
                _record_export_warning("Thuyết minh chi tiết Khung không gian 3D", exc)

        try:
            _add_figure_png(
                doc,
                render_frame_fn(audit_bundle),
                f"Hình 3.1. Biểu đồ Bao Mô-men uốn khung phẳng 2D — {getattr(audit_bundle, 'frame_title', '')} ({len(audit_bundle.combo_solutions)} tổ hợp TTGH1)",
            )
        except Exception as exc:
            _record_export_warning("Hình 3.1 (Biểu đồ bao mô-men khung)", exc)

        audit_c_u1 = "ULS-1" if "ULS-1" in audit_bundle.combo_solutions else next(iter(audit_bundle.combo_solutions.keys()), "")
        if audit_c_u1:
            n_audit_rows = build_nodes_audit_rows(audit_bundle, audit_c_u1)
            if n_audit_rows:
                _add_paragraph(
                    doc,
                    f"Bảng 3.0.0a. Danh mục Nút, Tọa độ, Liên kết, Tải nút, Chuyển vị giải ra & Phản lực gối ({audit_c_u1}):",
                    size_pt=10.5,
                    bold=True,
                    space_before=4,
                )
                _add_styled_table(
                    doc,
                    ["Nút", "(x, y) m", "Liên kết", "Tải nút (Fx/Fy/Mz)", "ux (mm)", "uy (mm)", "θz (mrad)", "Phản lực (Rx/Ry/Mz)"],
                    [
                        [
                            r["Nút"],
                            f"({r['x (m)']:.2f}, {r['y (m)']:.2f})",
                            r["Liên kết"],
                            f"{r['Fx tải (kN)']:.1f} / {r['Fy tải (kN)']:.1f} / {r['Mz tải (kNm)']:.1f}",
                            f"{r['ux (mm)']:+.3f}",
                            f"{r['uy (mm)']:+.3f}",
                            f"{r['θz (mrad)']:+.4f}",
                            f"{r['Rx gối (kN)']:.1f} / {r['Ry gối (kN)']:.1f} / {r['Mz gối (kNm)']:.1f}"
                            if r["Liên kết"] != "Tự do (3 DOF)"
                            else "—",
                        ]
                        for r in n_audit_rows
                    ],
                    font_size=7.8,
                )

            m_audit_rows = build_members_audit_rows(audit_bundle, audit_c_u1)
            if m_audit_rows:
                _add_paragraph(
                    doc,
                    f"Bảng 3.0.0b. Danh mục Phần tử Dầm–Cột, Đặc trưng độ cứng (A, I, EA, EI), Tải gán w, Lực ngàm & Nội lực ({audit_c_u1}):",
                    size_pt=10.5,
                    bold=True,
                    space_before=4,
                )
                _add_styled_table(
                    doc,
                    ["Phần tử", "Nút i→j", "L (m)", "b×h", "I (cm⁴)", "EI (kN·m²)", "w (kN/m)", "N_i", "V_i / V_j", "M_i / M⁺ / M_j"],
                    [
                        [
                            r["Phần tử"],
                            r["Nút i → j"],
                            f"{r['L (m)']:.2f}",
                            r["b×h (mm)"],
                            f"{r['I (cm⁴)']:.0f}",
                            f"{r['EI (kN·m²)']:.0f}",
                            f"{r['w (kN/m)']:.2f}",
                            f"{r['N_i (kN)']:.1f}",
                            f"{r['V_i (kN)']:.1f} / {r['V_j (kN)']:.1f}",
                            f"{r['M_i (kNm)']:.1f} / {r['M⁺_max (kNm)']:.1f} / {r['M_j (kNm)']:.1f}",
                        ]
                        for r in m_audit_rows
                    ],
                    font_size=7.6,
                )

        bench_checks = run_solver_benchmarks()
        if bench_checks:
            _add_paragraph(
                doc,
                "Bảng 3.0.1. Kiểm chứng độc lập nhân giải FEM 2D qua 5 bài toán chuẩn giải tích (Sức bền VL & Cơ học KC):",
                size_pt=10.5,
                bold=True,
                space_before=4,
            )
            bm_rows = [
                [
                    c.code,
                    c.case_name,
                    c.metric_name,
                    c.formula_ref,
                    f"{c.theory_val:.4f}",
                    f"{c.fem_val:.4f} {c.unit}",
                    f"{c.rel_err_pct:.4f}%",
                    "ĐẠT" if c.ok else "LỆCH",
                ]
                for c in bench_checks
            ]
            _add_styled_table(
                doc,
                ["Mã", "Bài toán chuẩn", "Đại lượng", "Công thức giải tích", "Lý thuyết", "FEM 2D", "Sai số", "KL"],
                bm_rows,
                font_size=8.0,
            )

        try:
            from core.analysis.verification_benchmarks import run_verification_manual_benchmarks

            vb_w = run_verification_manual_benchmarks()
            if vb_w.get("rows"):
                _add_paragraph(
                    doc,
                    "Bảng 3.0.2. Sổ tay Kiểm chứng Thuật toán độc lập 3D / TCVN (Verification Manual — Đối chiếu ETABS / SAFE / Giải tích):",
                    size_pt=10.5,
                    bold=True,
                    space_before=5,
                )
                _add_styled_table(
                    doc,
                    ["Mã", "Bài toán chuẩn", "Nguồn đối chiếu", "Lý thuyết / Chuẩn", "Kết quả phần mềm", "Sai số (%)", "KL"],
                    [
                        [
                            r["code"],
                            r["case"],
                            r["ref_standard"],
                            r["theory_val"],
                            r["app_val"],
                            f"{r['err_pct']:.3f}%",
                            "ĐẠT" if r["ok"] else "LỆCH",
                        ]
                        for r in vb_w["rows"]
                    ],
                    font_size=7.9,
                )
                _add_memo_block(doc, str(vb_w.get("memo_md", "")))
        except Exception as exc:
            _record_export_warning("Bảng 3.0.2 (Verification Manual 4 Benchmarks)", exc)

        eq_checks = verify_global_equilibrium_all_combos(audit_bundle)
        if eq_checks:
            _add_paragraph(doc, "Bảng 3.0a. Kiểm chứng cân bằng tĩnh học tổng thể (ΣFx=0, ΣFy=0, ΣMo=0):", size_pt=10.5, bold=True, space_before=4)
            eq_rows = [
                [
                    c.combo_code,
                    f"{c.applied_Fx_kN:.2f}",
                    f"{c.reaction_Rx_kN:.2f}",
                    f"{c.err_Fx_kN:.3f}",
                    f"{c.applied_Fy_down_kN:.2f}",
                    f"{c.reaction_Ry_up_kN:.2f}",
                    f"{c.err_Fy_kN:.3f}",
                    f"{c.err_MO_kNm:.2f}",
                    "ĐẠT" if c.ok else "LỖI",
                ]
                for c in eq_checks
            ]
            _add_styled_table(
                doc,
                ["Tổ hợp", "ΣFx tải", "ΣRx gối", "ΔFx", "ΣFy xuống", "ΣRy lên", "ΔFy", "ΔMo", "KL"],
                eq_rows,
                font_size=8.5,
            )

        if "ULS-1" in audit_bundle.combo_solutions:
            b_checks = verify_beam_statics(audit_bundle, "ULS-1")
            if b_checks:
                _add_paragraph(doc, "Bảng 3.0b. Đối chiếu giải tích tĩnh học từng nhịp dầm (Tổ hợp ULS-1):", size_pt=10.5, bold=True, space_before=4)
                bc_rows = [
                    [
                        b.beam_id,
                        b.story_name,
                        f"{b.w_kN_m:.2f}",
                        f"{b.M0_fem_kNm:.2f}",
                        f"{b.M0_theory_kNm:.2f}",
                        f"{b.err_M_kNm:.3f}",
                        f"{b.dV_fem_kN:.1f} / {b.dV_theory_kN:.1f}",
                        "KHỚP" if b.ok else "LỆCH",
                    ]
                    for b in b_checks
                ]
                _add_styled_table(
                    doc,
                    ["Dầm", "Tầng", "w (kN/m)", "M₀ FEM", "wL²/8", "ΔM", "ΔV / wL", "KL"],
                    bc_rows,
                    font_size=8.5,
                )

            st_checks = verify_story_axial_equilibrium(audit_bundle, "ULS-1")
            if st_checks:
                _add_paragraph(doc, "Bảng 3.0c. Kiểm chứng cân bằng lực dọc cột theo mặt cắt tầng (ULS-1):", size_pt=10.5, bold=True, space_before=4)
                sc_rows = [
                    [
                        s.story_name,
                        f"+{s.elevation_top_m:.2f}",
                        f"{s.sum_load_above_kN:.2f}",
                        f"{s.sum_col_N_kN:.2f}",
                        f"{s.err_N_kN:.2f}",
                        "KHỚP" if s.ok else "LỆCH",
                    ]
                    for s in st_checks
                ]
                _add_styled_table(
                    doc,
                    ["Tầng", "Cao độ (m)", "ΣP từ tầng lên mái (kN)", "ΣN cột (kN)", "ΔN (kN)", "KL"],
                    sc_rows,
                    font_size=8.5,
                )

            jt_checks = verify_joint_equilibrium(audit_bundle, "ULS-1")
            if jt_checks:
                _add_paragraph(doc, "Bảng 3.0d. Kiểm chứng cân bằng lực & mô men tại toàn bộ nút khung tự do (ULS-1):", size_pt=10.5, bold=True, space_before=4)
                jt_rows = [
                    [
                        j.node_label,
                        f"({j.x_m:.2f}, {j.y_m:.2f})",
                        f"{j.ext_Fx_kN:.2f} / {j.sum_Fx_mem_kN:.2f}",
                        f"{j.err_Fx_kN:.4f}",
                        f"{j.ext_Fy_kN:.2f} / {j.sum_Fy_mem_kN:.2f}",
                        f"{j.err_Fy_kN:.4f}",
                        f"{j.err_Mz_kNm:.4f}",
                        "ĐẠT" if j.ok else "LỖI",
                    ]
                    for j in jt_checks
                ]
                _add_styled_table(
                    doc,
                    ["Nút", "(x, y) m", "Fx tải / ΣFx", "ΔFx", "Fy tải / ΣFy", "ΔFy", "ΔMz", "KL"],
                    jt_rows,
                    font_size=8.2,
                )

        wind_c = pick_wind_audit_combo(audit_bundle)
        sh_checks = verify_story_shear_equilibrium(audit_bundle, wind_c)
        if sh_checks:
            _add_paragraph(
                doc,
                f"Bảng 3.0e. Kiểm chứng cân bằng lực cắt gió cột theo mặt cắt tầng (Tổ hợp {wind_c}):",
                size_pt=10.5,
                bold=True,
                space_before=4,
            )
            sh_rows = [
                [
                    s.story_name,
                    f"+{s.elevation_top_m:.2f}",
                    f"{s.sum_wind_above_kN:.2f}",
                    f"{s.sum_col_V_kN:.2f}",
                    f"{s.err_V_kN:.2f}",
                    "KHỚP" if s.ok else "LỆCH",
                ]
                for s in sh_checks
            ]
            _add_styled_table(
                doc,
                ["Tầng", "Cao độ (m)", "ΣF gió trên tầng (kN)", "ΣV cột (kN)", "ΔV (kN)", "KL"],
                sh_rows,
                font_size=8.5,
            )

    _add_paragraph(doc, "3.1. Thiết kế Bản sàn BTCT", size_pt=11.5, bold=True, space_before=6)
    if results.slab_results:
        s_rows = [
            [
                f"{r['story_name']} - {r.get('full_panel_id', r['panel_id'])}",
                f"{r['lx_m']:.2f}×{r['ly_m']:.2f}",
                f"{r['thickness_mm']}",
                r.get("finishing_preset", "Mặc định"),
                f"{r['q_design_kN_m2']:.2f}",
                r["bot_short"]["label"],
                r["top_short"]["label"],
                f"{r['est_deflection_mm']}/{r['allow_deflection_mm']}",
                r["overall_status"],
            ]
            for r in results.slab_results
        ]
        _add_styled_table(
            doc,
            ["Ô sàn", "Lx×Ly (m)", "h (mm)", "Preset", "q_tt", "Thép dưới L1", "Thép mũ L1", "Võng f/[f]", "KL"],
            s_rows,
            font_size=8.3,
        )
        worst_slab = max(results.slab_results, key=lambda x: max(x["forces"]["M1_span_kNm_m"], x["forces"]["MI_sup_kNm_m"]))
        _add_memo_block(doc, build_slab_calc_memo(info, worst_slab))
        if any(x.get('continuity_balanced') for x in results.slab_results):
            from core.design.slab_continuity import build_slab_continuity_memo
            _add_memo_block(doc, build_slab_continuity_memo(info, results.slab_results))
    else:
        _add_paragraph(doc, "Chưa chạy module thiết kế bản sàn ở Bước 4.", size_pt=10.5, italic=True)

    _add_paragraph(doc, "3.2. Thiết kế Hệ Dầm BTCT (Dầm chính, Dầm dọc & Dầm phụ)", size_pt=11.5, bold=True, space_before=6)
    if results.beam_results:
        b_rows = [
            [
                r["beam_id"],
                r.get("beam_type", "Dầm chính"),
                r["story_name"],
                f"{r['b_mm']}×{r['h_mm']}",
                r["top_left"]["rebar_label"],
                r["bot_mid"]["rebar_label"],
                r["top_right"]["rebar_label"],
                r["shear"]["label"],
                r["overall_status"],
            ]
            for r in results.beam_results
        ]
        _add_styled_table(
            doc,
            ["Ký hiệu", "Loại", "Tầng", "b×h", "Gối trái", "Nhịp dưới", "Gối phải", "Đai", "KL"],
            b_rows,
            font_size=8.3,
        )
        for b_kind in ("Dầm chính", "Dầm dọc", "Dầm phụ"):
            sub_b = [x for x in results.beam_results if x.get("beam_type", "Dầm chính") == b_kind]
            if sub_b:
                worst_b = max(sub_b, key=lambda x: max(x["top_left"]["moment_kNm"], x["bot_mid"]["moment_kNm"]))
                _add_memo_block(doc, build_beam_calc_memo(info, worst_b))
        try:
            _add_figure_png(
                doc,
                render_beam_fn(info, results.beam_results),
                "Hình 3.2. Mặt cắt dọc bố trí cốt thép tuyến Dầm liên tục / Dầm điển hình (TCVN 5574:2018)",
            )
        except Exception as exc:
            _record_export_warning("Hình 3.2 (Mặt cắt dọc cốt thép dầm)", exc)

        _anch_list = check_beam_end_anchorage_tcvn5574(info, results.beam_results)
        if _anch_list:
            _anch_warn = [a for a in _anch_list if not a["ok"]]
            _anch_show = _anch_warn if _anch_warn else _anch_list[:12]
            _add_paragraph(
                doc,
                "Kiểm tra Neo thép gối dầm vào Cột biên (TCVN 5574:2018 §10.3.2): "
                + (
                    f"Cảnh báo {len(_anch_warn)}/{len(_anch_list)} đầu gối biên có mặt cột mỏng cần lưu ý neo."
                    if _anch_warn
                    else f"Toàn bộ {len(_anch_list)}/{len(_anch_list)} đầu gối biên đạt điều kiện neo (bẻ móc 90° theo quy định)."
                ),
                size_pt=10.2,
                bold=True,
                space_before=5,
            )
            _anch_rows = [
                [
                    a["beam_id"],
                    a["end_label"],
                    f"{a['col_axis']} ({a['col_section']})",
                    f"{a['h_col_dir_mm']}",
                    a["rebar_label"],
                    f"{a['l_an_mm']}",
                    f"{a['l_horiz_mm']} / {a['l_horiz_min_mm']}",
                    f"{a['hook_leg_mm']}",
                    a["status_label"].replace("✅ ", "").replace("⚠️ ", ""),
                ]
                for a in _anch_show
            ]
            _add_styled_table(
                doc,
                ["Dầm", "Đầu gối", "Cột biên", "Mặt cột (mm)", "Thép gối", "l_an (mm)", "Ngang có/YC", "Móc 90° (mm)", "Đánh giá"],
                _anch_rows,
                font_size=8.2,
            )
    else:
        _add_paragraph(doc, "Chưa chạy module thiết kế dầm ở Bước 4.", size_pt=10.5, italic=True)

    _dk_des_rows = getattr(results, "tie_beam_results", None) or []
    if _dk_des_rows:
        _dk_pl_w = (info.get_sub_column_role_labels().get("plinth_label", "Đà kiềng") if hasattr(info, "get_sub_column_role_labels") else "Đà kiềng")
        _add_paragraph(doc, f"Bảng 3.2b. Thiết kế Cốt thép Hệ {_dk_pl_w} tại cốt ±0.00 (DK-...):", size_pt=10.5, bold=True, space_before=5)
        _add_styled_table(
            doc,
            ["Ký hiệu", "Trục", "L (m)", "b×h", "Gối trái", "Nhịp dưới", "Gối phải", "Đai", "KL"],
            [
                [
                    x["beam_id"],
                    x.get("axis_label", ""),
                    f"{x['span_m']:.2f}",
                    f"{x['b_mm']}×{x['h_mm']}",
                    x["top_left"]["rebar_label"],
                    x["bot_mid"]["rebar_label"],
                    x["top_right"]["rebar_label"],
                    x["shear"]["label"],
                    x["overall_status"],
                ]
                for x in _dk_des_rows
            ],
            font_size=8.3,
        )

    _add_paragraph(doc, "3.3. Thiết kế Cột nén lệch tâm (Kiểm tra 2 phương X–Y)", size_pt=11.5, bold=True, space_before=6)
    if results.column_results:
        c_rows = [
            [
                r["col_id"],
                r["story_name"],
                f"{r['b_mm']}×{r['h_mm']}",
                f"{r['N_design_kN']:.1f}",
                f"{r['M_design_kNm']:.1f}",
                r["rebar_label"],
                f"{r['mu_total_pct']}%",
                r["stirrup_label"],
                r["overall_status"],
            ]
            for r in results.column_results
        ]
        _add_styled_table(
            doc, ["Ký hiệu", "Tầng", "b×h", "N_tt (kN)", "M_tt (kNm)", "Thép dọc", "μ (%)", "Thép đai", "KL"], c_rows, font_size=8.8
        )
        _sc_cols_w = [r for r in results.column_results if r.get("short_column_stair")]
        if _sc_cols_w:
            _sc_ids_w = ", ".join(str(r.get("col_id", "")) for r in _sc_cols_w[:10])
            _add_paragraph(
                doc,
                f"Kiểm soát Cột ngắn chiếu nghỉ cầu thang ({len(_sc_cols_w)} đoạn cột: {_sc_ids_w}): "
                "Khuếch đại lực cắt 1.5·V, kiểm tra cắt nén chéo 0.3·Rb·b·h0 và tự động thắt đai dày a100 suốt chiều cao thân cột.",
                size_pt=9.8,
                bold=True,
                space_before=4,
            )
        worst_col = max(results.column_results, key=lambda x: x["N_design_kN"])
        _add_memo_block(doc, build_column_calc_memo(info, worst_col))
        try:
            from core.design.advanced_tcvn_checks import check_column_biaxial_tcvn5574

            _bx_w = check_column_biaxial_tcvn5574(
                worst_col, info.materials.concrete_grade, info.materials.main_rebar_grade
            )
            if _bx_w.get("fiber_memo_md"):
                _add_memo_block(doc, str(_bx_w["fiber_memo_md"]))
        except Exception as exc:
            _record_export_warning("Thuyết minh Tích phân Thớ 3D cột (§8.1.2.7)", exc)
        try:
            _add_figure_png(
                doc,
                render_col_fn(info, worst_col),
                f"Hình 3.3. Biểu đồ Tương tác N–Mx & N–My kiểm tra nén lệch tâm xiên 2 phương — Cột {worst_col['col_id']}",
            )
        except Exception as exc:
            _record_export_warning("Hình 3.3 (Biểu đồ tương tác N-Mx & N-My cột)", exc)
    else:
        _add_paragraph(doc, "Chưa chạy module thiết kế cột khung ở Bước 4.", size_pt=10.5, italic=True)

    _sub_role_wrc3 = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"col_label": "Cổ móng", "code_prefix": "CM"}
    _nk_des_rows = getattr(results, "neck_column_results", None) or []
    if _nk_des_rows:
        _add_paragraph(doc, f"Bảng 3.3b. Thiết kế Cốt thép đốt cột {_sub_role_wrc3['col_label']} ({_sub_role_wrc3['code_prefix']}-... — đồng bộ ≥ thép cột Tầng 1):", size_pt=10.5, bold=True, space_before=5)
        _add_styled_table(
            doc,
            ["Ký hiệu", "Trục", "b×h", "N_tt (kN)", "Mx/My (kNm)", "As yc/bt (mm²)", "Thép chờ chọn", "μ (%)", "KL"],
            [
                [
                    x["col_id"],
                    x.get("axis_label", ""),
                    f"{x['b_mm']}×{x['h_mm']}",
                    f"{x['N_design_kN']:.1f}",
                    f"{x.get('Mx_max_kNm', x['M_design_kNm']):.1f}/{x.get('My_max_kNm', 0.0):.1f}",
                    f"{x['As_total_req_mm2']:.0f}/{x['As_total_prov_mm2']:.0f}",
                    x["rebar_label"],
                    f"{x['mu_total_pct']:.2f}",
                    x["overall_status"],
                ]
                for x in _nk_des_rows
            ],
            font_size=8.3,
        )

