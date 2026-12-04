"""Xuất Chương 1, 2 (Thông số & Tải trọng) và Chương 4, 5 (BOQ & Kết luận) Thuyết minh Word."""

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


def _append_chapters_1_2(
    doc: Document,
    info: ProjectInfo,
    effective_layers: Any,
    k_col_eccentricity: float,
    _record_export_warning: Callable[[str, Exception], None],
    render_plan_fn: Callable[[ProjectInfo], bytes | None],
    building_analysis=None,
) -> None:
    """Dựng Chương 1 (Tiêu chuẩn, Vật liệu & Chọn sơ bộ) và Chương 2 (Tải trọng, Gió & Truyền tải 4 cấp)."""
    # --- CHƯƠNG 1: TIÊU CHUẨN, VẬT LIỆU & CHỌN SƠ BỘ TIẾT DIỆN ---
    _add_chapter_heading(doc, "CHƯƠNG 1. CƠ SỞ TIÊU CHUẨN, VẬT LIỆU & CHỌN SƠ BỘ TIẾT DIỆN")

    std_registry = get_project_standards_registry(info, k_ecc=k_col_eccentricity)
    _add_paragraph(
        doc,
        f"1.0. Danh mục Văn bản Pháp lý, Quy chuẩn & Tiêu chuẩn áp dụng ({len(std_registry)} văn bản — cập nhật 2026)",
        size_pt=11.5,
        bold=True,
        space_before=4,
    )
    _add_paragraph(
        doc,
        "Hồ sơ được tính toán, kiểm tra và lập thuyết minh tuân thủ đồng bộ khung pháp lý hiện hành "
        "(Luật Xây dựng 135/2025/QH15; Nghị định 206, 207, 212, 217/2026/NĐ-CP; Thông tư 34/2026/TT-BXD; "
        "Thông tư 12/2021/TT-BXD — VBHN 36/2026), Quy chuẩn kỹ thuật quốc gia (QCVN 02:2022/BXD, QCVN 03:2022/BXD) "
        "và hệ thống Tiêu chuẩn thiết kế hiện hành (TCVN 13967:2024, TCVN 2737:2023, TCVN 5574:2018, "
        "TCVN 9386-1 & 5:2025, TCVN 1651-1 & 2:2018, TCVN 9362:2012, TCVN 10304:2025, TCVN 9351/9393/9394/4453).",
        size_pt=10.2,
        space_after=4,
    )
    std_tbl_rows = [
        [
            r["Nhóm"],
            r["Ký hiệu"],
            f"{r['Tên văn bản / Tiêu chuẩn']}\n→ {r['Phạm vi áp dụng trong hệ thống']}",
            r["Đang áp dụng cho dự án"],
        ]
        for r in std_registry
    ]
    _add_styled_table(
        doc,
        ["Nhóm", "Ký hiệu", "Tên văn bản / Tiêu chuẩn & Phạm vi áp dụng", "Áp dụng cho dự án"],
        std_tbl_rows,
        font_size=8.2,
    )

    conc = get_concrete(info.materials.concrete_grade)
    r_main = get_rebar(info.materials.main_rebar_grade)
    r_slab = get_rebar(info.materials.slab_rebar_grade)
    r_stir = get_rebar(info.materials.stirrup_rebar_grade)

    _add_paragraph(doc, "1.1. Thông số cơ lý vật liệu tính toán", size_pt=11.5, bold=True, space_before=6)
    mat_rows = [
        (f"Bê tông kết cấu {conc.name} (~{conc.equiv_mac})", f"Rb = {conc.Rb} MPa; Rbt = {conc.Rbt} MPa; Eb = {conc.Eb:,.0f} MPa"),
        (f"Thép dọc dầm, cột, móng ({r_main.name})", f"Rs = {r_main.Rs} MPa; Rsc = {r_main.Rsc} MPa; ξR = {calc_xi_R(r_main.name)}; αR = {calc_alpha_R(r_main.name)}"),
        (f"Thép bản sàn & cầu thang ({r_slab.name})", f"Rs = {r_slab.Rs} MPa; αR = {calc_alpha_R(r_slab.name)}"),
        (f"Thép đai chịu cắt ({r_stir.name})", f"Rsw = {r_stir.Rsw} MPa; Es = {r_stir.Es:,.0f} MPa"),
    ]
    _add_styled_table(doc, ["Loại vật liệu", "Chỉ tiêu cơ lý tính toán (TCVN 5574:2018)"], mat_rows, font_size=10.0)

    _add_paragraph(doc, "1.2. Chọn sơ bộ kích thước kết cấu theo tiêu chuẩn", size_pt=11.5, bold=True, space_before=6)
    prelim = calc_preliminary_sizing(
        info,
        finishing_layers=effective_layers,
        k_col_eccentricity=k_col_eccentricity,
    )
    chosen_labels = [
        f"h_s = {info.preliminary.slab_h_mm} mm",
        f"{info.preliminary.main_beam_b_mm} × {info.preliminary.main_beam_h_mm} mm",
        f"{info.preliminary.sec_beam_b_mm} × {info.preliminary.sec_beam_h_mm} mm",
        f"{info.preliminary.col_b_mm} × {info.preliminary.col_h_mm} mm",
        "Chi tiết Bước 4",
    ]
    pre_rows = [
        [
            it.element_name,
            it.governing_input,
            it.formula_used,
            it.calc_range,
            it.recommended_size,
            chosen_labels[i] if i < len(chosen_labels) else it.recommended_size,
        ]
        for i, it in enumerate(prelim.items)
    ]
    _add_styled_table(
        doc,
        ["Cấu kiện", "Thông số bất lợi", "Công thức chọn sơ bộ", "Khoảng tính toán", "Đề xuất", "Kích thước chọn"],
        pre_rows,
        font_size=8.3,
    )
    for it in prelim.items:
        _add_paragraph(doc, f"• {it.element_name}: {it.calc_memo}", size_pt=10.0, space_after=2)
    _add_memo_block(doc, build_column_k_factor_memo(prelim.k_col_eccentricity))
    _add_memo_block(doc, build_preliminary_glossary_memo())

    try:
        _add_figure_png(
            doc,
            render_plan_fn(info),
            f"Hình 1.1. Mặt bằng kết cấu lưới trục, cột, dầm, ban công & cầu thang — {info.project_name}",
        )
    except Exception as exc:
        _record_export_warning("Hình 1.1 (Mặt bằng kết cấu)", exc)

    # --- CHƯƠNG 2: TẢI TRỌNG, GIÓ 2 PHƯƠNG & SƠ ĐỒ TRUYỀN TẢI 4 CẤP ---
    _add_chapter_heading(doc, "CHƯƠNG 2. TẢI TRỌNG TÁC DỤNG & TỔ HỢP TẢI TRỌNG (TCVN 2737:2023)")
    wind_gf = float(info.wind_gf)
    parapet_h = float(info.parapet_height_m)
    wind_rows_y = calc_wind_loads_by_story(info, direction="Y", gust_factor_Gf=wind_gf, parapet_height_m=parapet_h)
    wind_rows_x = calc_wind_loads_by_story(info, direction="X", gust_factor_Gf=wind_gf, parapet_height_m=parapet_h)
    _add_memo_block(doc, build_load_calc_memo(info, effective_layers, wind_rows_y, "Y"))

    if info.special_loads:
        _add_paragraph(doc, "Bảng 2.0. Danh mục tải trọng đặc biệt trên ô sàn (Bồn nước, thiết bị...):", size_pt=10.5, bold=True, space_before=4)
        sp_rows = [
            [
                sp.load_id,
                info.stories[sp.story_index].name if 0 <= sp.story_index < len(info.stories) else f"T{sp.story_index + 1}",
                sp.bay_key,
                sp.name,
                f"{sp.gk_kN:.1f}",
                f"{sp.qk_kN:.1f}",
                f"{sp.gamma_f_g:.2f} / {sp.gamma_f_q:.2f}",
            ]
            for sp in info.special_loads
        ]
        _add_styled_table(
            doc,
            ["Mã", "Tầng", "Mã ô", "Tên tải đặc biệt", "gk (kN)", "qk (kN)", "γf_g / γf_q"],
            sp_rows,
            font_size=8.8,
        )

    if wind_rows_y:
        _add_paragraph(doc, f"Bảng 2.1a. Tải trọng gió theo phương dọc Y (Gf = {wind_gf:.2f}, chắn mái {parapet_h:.1f} m):", size_pt=10.5, bold=True, space_before=4)
        w_table_y = [
            [
                r.story_name,
                f"+{r.elevation_m:.2f}",
                f"{r.ze_m:.2f}",
                f"{r.k_ze:.4f} / {getattr(r, 'k_h', r.k_ze):.4f}",
                f"+{r.c_windward} / {r.c_leeward}",
                f"{r.wd_total_kN_m2:.3f}",
                f"{r.force_d_kN:.1f}",
            ]
            for r in wind_rows_y
        ]
        _add_styled_table(
            doc,
            ["Tầng", "Cao độ (m)", "ze (m)", "k(ze) / k(h)", "c đẩy/hút", "Wd (kN/m²)", "Lực gió Fd (kN)"],
            w_table_y,
            font_size=9.0,
        )

    if wind_rows_x:
        _w_exp = str(getattr(info, "wind_side_exposure", "Độc lập (không che chắn)") or "Độc lập (không che chắn)")
        _w_nb = max(0.0, float(getattr(info, "wind_neighbor_height_m", 0.0) or 0.0))
        _has_shield_x = (_w_exp != "Độc lập (không che chắn)") and (_w_nb > 1e-4)
        _wx_hdr_note = f"; {_w_exp}, nhà bên cao {_w_nb:.1f} m" if _has_shield_x else "; Độc lập (không che chắn)"
        _add_paragraph(
            doc,
            f"Bảng 2.1b. Tải trọng gió theo phương ngang X (Gf = {wind_gf:.2f}, chắn mái {parapet_h:.1f} m{_wx_hdr_note}):",
            size_pt=10.5,
            bold=True,
            space_before=4,
        )
        w_table_x = [
            [
                r.story_name,
                f"+{r.elevation_m:.2f}",
                f"{r.ze_m:.2f}",
                f"{r.k_ze:.4f} / {getattr(r, 'k_h', r.k_ze):.4f}",
                f"+{r.c_windward} / {r.c_leeward}",
                f"{r.wd_total_kN_m2:.3f}",
                f"{r.force_d_kN:.1f}",
                *( [getattr(r, "shielded_note", "") or "Độc lập (100%)"] if _has_shield_x else [] ),
            ]
            for r in wind_rows_x
        ]
        _wx_cols = ["Tầng", "Cao độ (m)", "ze (m)", "k(ze) / k(h)", "c đẩy/hút", "Wd (kN/m²)", "Lực gió Fd (kN)"]
        if _has_shield_x:
            _wx_cols.append("Che chắn hông")
        _add_styled_table(doc, _wx_cols, w_table_x, font_size=8.8 if _has_shield_x else 9.0)
        if _has_shield_x:
            _add_paragraph(
                doc,
                f"Lưu ý thẩm tra: Gió phương X áp dụng chế độ {_w_exp} với nhà kế bên cao {_w_nb:.1f} m "
                "(phần vượt trên mái nhà bên vẫn chịu 100% áp lực gió; gió mặt tiền phương Y giữ nguyên 100%).",
                size_pt=9.5,
                italic=True,
                space_after=4,
            )

    from exporters.word_report_seismic import append_seismic_word_section
    append_seismic_word_section(doc, info, effective_layers, building_analysis, _add_paragraph, _add_styled_table)

    _add_paragraph(
        doc,
        "2.2. Sơ đồ truyền tải trọng 4 cấp (Sàn/Thang/BC → Dầm → Cột → Móng) & Kiểm soát bảo toàn",
        size_pt=11.5,
        bold=True,
        space_before=8,
    )
    lt_report = build_full_load_transfer_report(info, finishing_layers=effective_layers)
    lt_src_rows = [
        [
            src_name,
            f"{v_std:,.1f}",
            f"{lt_report.source_totals_des_kN.get(src_name, 0.0):,.1f}",
            f"{round(100.0 * lt_report.source_totals_des_kN.get(src_name, 0.0) / max(lt_report.total_source_des_kN, 1e-6), 1):.1f}%",
        ]
        for src_name, v_std in lt_report.source_totals_std_kN.items()
    ]
    lt_src_rows.append(
        [
            f"TỔNG NGUỒN TẢI ĐẦU VÀO (γ_n = {lt_report.gamma_n})",
            f"{lt_report.total_source_std_kN:,.1f}",
            f"{lt_report.total_source_des_kN:,.1f}",
            "100.0%",
        ]
    )
    if lt_report.live_load_reduction_applied and lt_report.live_load_reduction_des_kN > 0:
        lt_src_rows.append(
            [
                "Giảm hoạt tải theo số tầng ψ_n (TCVN 2737 §8.3.3)",
                f"-{lt_report.live_load_reduction_std_kN:,.1f}",
                f"-{lt_report.live_load_reduction_des_kN:,.1f}",
                "Áp dụng Cột & Móng",
            ]
        )
    lt_src_rows.append(
        [
            "TỔNG TẢI XUỐNG NỀN MÓNG (ĐỐI CHIẾU)",
            f"{lt_report.total_at_foundations_std_kN:,.1f}",
            f"{lt_report.total_at_foundations_des_kN:,.1f}",
            "ĐẠT" if lt_report.balance_ok else "LỆCH",
        ]
    )
    _add_styled_table(
        doc,
        ["Nguồn tải trọng / Cấp đối chiếu", "Tiêu chuẩn (kN)", "Tính toán (kN)", "Tỷ trọng / KL"],
        lt_src_rows,
        font_size=9.0,
    )
    if lt_report.foundation_items:
        _add_paragraph(doc, "Bảng tổng hợp tải trọng truyền xuống hệ móng theo trục:", size_pt=10.5, bold=True, space_before=4)
        lt_fnd_rows = [
            [
                f.foundation_id,
                f.axes_included,
                f"{f.N_dead_std_kN:,.1f}",
                f"{f.N_live_std_kN:,.1f}",
                f"{f.N_std_total_kN:,.1f}",
                f"{f.N_design_total_kN:,.1f}",
                f"{f.share_pct:.1f}%",
            ]
            for f in lt_report.foundation_items
        ]
        _add_styled_table(
            doc,
            ["Ký hiệu móng", "Trục cột", "TT tc (kN)", "HT tc (kN)", "Tổng N_tc (kN)", "Tổng N_tt (kN)", "Tỷ trọng"],
            lt_fnd_rows,
            font_size=8.8,
        )
    _add_memo_block(doc, build_load_transfer_memo(info, lt_report))


def _append_chapters_4_5(
    doc: Document,
    info: ProjectInfo,
    results: ProjectResults,
    boq_report: BOQReport | None,
    boq_settings: Any,
    _record_export_warning: Callable[[str, Exception], None],
) -> None:
    """Dựng Chương 4 (Nền móng, Cầu thang & Cấu kiện phụ) và Chương 5 (Tổng hợp khối lượng BOQ & BBS 11.7m)."""
    # --- CHƯƠNG 4: NỀN MÓNG, CẦU THANG & CẤU KIỆN PHỤ ---
    _add_chapter_heading(doc, "CHƯƠNG 4. THIẾT KẾ NỀN MÓNG, CẦU THANG & CẤU KIỆN PHỤ")

    _add_paragraph(doc, f"4.1. Thiết kế {info.soil.foundation_type}", size_pt=11.5, bold=True)
    if results.foundation_results:
        f_rows = []
        for r in results.foundation_results:
            extra = (
                f"{r['pile_count']} cọc {r['pile_section_mm']}×{r['pile_section_mm']}"
                if r["foundation_type"] == "Móng cọc ép"
                else f"p={r['p_base_std_kPa']}/{r['R0_allow_kPa']} kPa"
            )
            f_rows.append(
                [
                    r["foundation_id"],
                    r["axis_id"],
                    f"{r['N_design_kN']:.1f}",
                    f"{r['L_m']}×{r['B_m']}×{r['H_m']}",
                    extra,
                    f"{r['rebar_x_label']} | {r['rebar_y_label']}",
                    r["overall_status"],
                ]
            )
        _add_styled_table(
            doc, ["Ký hiệu", "Trục", "N_tt (kN)", "L×B×H (m)", "Cọc / Nền đất", "Thép đáy X | Y", "KL"], f_rows, font_size=8.8
        )
        worst_found = max(results.foundation_results, key=lambda x: x["N_design_kN"])
        _add_memo_block(doc, build_foundation_calc_memo(info, worst_found))

        # Bổ sung Kiểm tra Lún cộng tầng (TCVN 9362:2012) & Đà kiềng gánh lệch tâm biên
        try:
            settle_list = [calc_foundation_settlement_tcvn9362(info, fr, s_allow_mm=80.0) for fr in results.foundation_results]
            if settle_list:
                _add_paragraph(doc, "Bảng 4.1b. Kiểm tra độ lún ổn định theo phương pháp cộng lún từng lớp (TCVN 9362:2012):", size_pt=10.5, bold=True, space_before=4)
                _add_styled_table(
                    doc,
                    ["Ký hiệu móng", "Trục", "p_gl (kPa)", "H_a (m)", "Lún S (mm)", "Giới hạn [S]", "KL"],
                    [
                        [x["foundation_id"], x["axis_id"], f"{x['p_gl_kPa']:.1f}", f"{x['Ha_m']:.2f}", f"{x['S_total_mm']:.2f}", f"{x['S_allow_mm']:.0f} mm", "ĐẠT" if x["ok"] else "VƯỢT"]
                        for x in settle_list
                    ],
                    font_size=8.6,
                )
            from models.project_model import get_effective_tie_beam_dims
            from core.boq.concrete_boq import get_ground_slab_boq_details

            _gslab_w = get_ground_slab_boq_details(info)
            if _gslab_w.get("has_ground_slab"):
                _add_paragraph(
                    doc,
                    f"Kết cấu Sàn Tầng 1 (cốt ±0.000): {_gslab_w['system']} — Diện tích S = {_gslab_w['area_m2']:.2f} m², chiều dày h = {_gslab_w['thickness_mm']} mm.",
                    size_pt=9.8,
                    bold=True,
                )

            _gm_bw, _gm_hw = get_effective_tie_beam_dims(info)
            # Ưu tiên kiểm toán móng biên có lệch tâm ranh đất lớn nhất
            _edge_cands = []
            for _fr_w in results.foundation_results:
                _ed, _ld, _ = infer_default_edge_eccentricity_m(info, _fr_w)
                if _ed >= 0.15:
                    _edge_cands.append((_ed, _ld, _fr_w))
            if _edge_cands:
                _edge_cands.sort(key=lambda t: (t[0], float(t[2].get("N_design_kN", 0.0))), reverse=True)
                e_def, l_def, edge_found = _edge_cands[0]
                strap_w = design_eccentric_footing_and_strap_beam(
                    info,
                    edge_found,
                    eccentricity_m=e_def,
                    strap_span_m=l_def,
                    strap_b_mm=_gm_bw,
                    strap_h_mm=_gm_hw,
                )
                _add_memo_block(doc, strap_w["memo_md"])
        except Exception as exc:
            _record_export_warning("Bảng 4.1b (Kiểm tra lún TCVN 9362 & đà kiềng lệch tâm)", exc)
    else:
        _add_paragraph(doc, "Chưa chạy module thiết kế móng ở Bước 4.", size_pt=10.5, italic=True)

    if results.stair_results:
        _add_paragraph(doc, "4.2. Cầu thang bộ 2 vế & Dầm chiếu nghỉ", size_pt=11.5, bold=True, space_before=6)
        _add_memo_block(doc, build_stair_calc_memo(info, results.stair_results[0]))

    if results.aux_results:
        _add_paragraph(doc, "4.3. Cấu kiện phụ (Lanh tô & Bể ngầm)", size_pt=11.5, bold=True, space_before=6)
        for item in results.aux_results:
            _add_memo_block(doc, build_aux_calc_memo(info, item))

    # --- CHƯƠNG 5: TỔNG HỢP KHỐI LƯỢNG (BOQ) ---
    if boq_report is not None:
        _add_chapter_heading(doc, "CHƯƠNG 5. TỔNG HỢP KHỐI LƯỢNG KẾT CẤU (BOQ)")
        kpi = boq_report.kpi
        _add_paragraph(
            doc,
            f"Tổng bê tông kết cấu ({info.materials.concrete_grade}): {kpi['total_concrete_gross_m3']:.2f} m³ "
            f"({kpi['concrete_m3_per_m2']:.3f} m³/m² sàn) | Tổng cốt thép: {kpi['total_rebar_gross_kg']:,.1f} kg "
            f"({kpi['rebar_kg_per_m2']:.1f} kg/m² sàn) | Tổng ván khuôn: {kpi['total_formwork_gross_m2']:.1f} m² "
            f"| Đào đất: {kpi['total_excavation_m3']:.1f} m³ | Bê tông lót: {kpi['total_lean_concrete_m3']:.2f} m³.",
            size_pt=10.5,
        )

        if boq_report.story_summary_table:
            boq_rows = [
                [
                    r["Hạng mục / Tầng"],
                    f"{r['Bê tông (m³)']:.2f}",
                    f"{r['Cốt thép (kg)']:,.1f}",
                    f"{r['Ván khuôn (m²)']:.2f}",
                    f"{r['Hàm lượng thép (kg/m³ BT)']:.1f}",
                ]
                for r in boq_report.story_summary_table
            ]
            _add_styled_table(
                doc, ["Hạng mục / Tầng", "Bê tông (m³)", "Cốt thép (kg)", "Ván khuôn (m²)", "Hàm lượng (kg/m³)"], boq_rows, font_size=9.5
            )

        if boq_report.rebar_diameter_table:
            _add_paragraph(doc, "Bảng tổng hợp đặt hàng cốt thép theo đường kính:", size_pt=11, bold=True, space_before=6)
            reb_rows = [
                [
                    r["Đường kính"],
                    r["Loại thép"],
                    f"{r['Tổng chiều dài (m)']:,.1f}",
                    r["Quy đổi đặt hàng"],
                    f"{r['Khối lượng tổng (kg)']:,.1f}",
                    f"{r['Tỷ trọng (%)']:.1f}%",
                ]
                for r in boq_report.rebar_diameter_table
            ]
            _add_styled_table(
                doc, ["Đường kính", "Loại thép", "Chiều dài (m)", "Đặt hàng", "Khối lượng (kg)", "Tỷ trọng"], reb_rows, font_size=9.5
            )

        try:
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
            if bbs_items:
                from exporters.report_dot16_20_sections import (
                    append_dot16_20_word_sections,
                    compute_synced_cutting_for_report,
                )
                cut_res, _g_mode_w, _g_lbl_w = compute_synced_cutting_for_report(info, bbs_items, boq_report)
                tots = cut_res["totals"]
                _add_paragraph(
                    doc,
                    f"5.2. Tổng hợp Bảng Số hiệu thép (BBS — {len(bbs_items)} số hiệu SH) & Tối ưu cắt thép cây 11.7m (TCVN 1651:2018):",
                    size_pt=11,
                    bold=True,
                    space_before=6,
                )
                _add_paragraph(
                    doc,
                    f"KL thiết kế (BBS): {tots['design_kg']:,.1f} kg | KL cần đặt mua: {tots['purchase_kg']:,.1f} kg | "
                    f"Đề-xê tái sử dụng (≥ 1.0m): {tots['reusable_kg']:,.1f} kg | Phế liệu vụn: {tots['scrap_kg']:,.1f} kg "
                    f"(Hao hụt tổng: {tots['overall_waste_pct']:.2f}%).",
                    size_pt=10.0,
                    space_after=4,
                )
                cut_rows = [
                    [
                        r["Đường kính"],
                        r["Quy cách"],
                        str(r["Số cây 11.7m cần mua"]),
                        f"{r['KL thiết kế (kg)']:,.1f}",
                        f"{r['KL cần mua (kg)']:,.1f}",
                        f"{r['Đề-xê tái dùng (kg)']:,.1f}",
                        f"{r['Hao hụt tổng (%)']:.2f}%",
                    ]
                    for r in cut_res.get("summary_rows", [])
                ]
                if cut_rows:
                    _add_styled_table(
                        doc,
                        ["Đường kính", "Quy cách", "Số cây 11.7m", "KL TK (kg)", "KL mua (kg)", "Đề-xê (kg)", "Hao hụt"],
                        cut_rows,
                        font_size=8.8,
                    )
                append_dot16_20_word_sections(doc, info, results, boq_report, cut_res, _g_lbl_w)
        except Exception as exc:
            _record_export_warning("Mục 5.2 (Bảng BBS & tối ưu cắt thép 11.7m)", exc)

