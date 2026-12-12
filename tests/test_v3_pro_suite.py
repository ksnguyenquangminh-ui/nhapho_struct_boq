"""Bộ kiểm thử hồi quy V3: kiểm chứng 100% các nâng cấp chuyên sâu (TT 34/2026, FEM Audit, Dầm liên tục, SLS/Biaxial, BOQ-BBS, 3D, DXF & Word PNG)."""

import io

import ezdxf
from docx import Document
from openpyxl import load_workbook

from config.standards_registry import get_project_standards_registry
from core.analysis.building_analysis import analyze_full_building
from core.analysis.fem_audit_report import (
    build_beam_hand_check,
    build_column_hand_check,
    build_comprehensive_analysis_memo,
    build_joint_hand_check,
    build_members_audit_rows,
    build_nodes_audit_rows,
)
from core.boq import BOQSettings
from core.boq.bbs_cost_sync import (
    build_scenario_snapshot,
    calc_structural_cost_estimate,
    export_cost_estimate_excel_bytes,
    get_default_unit_prices,
    sync_boq_report_with_bbs,
)
from core.boq.boq_aggregator import aggregate_project_boq
from core.design.advanced_tcvn_checks import (
    check_beam_sls_tcvn5574,
    check_column_biaxial_tcvn5574,
    plot_column_nm_interaction_2d,
)
from core.design.beam_design import design_beam
from core.design.continuous_beam_design import apply_continuous_beam_design_rules, group_beam_lines
from core.loads.dead_live_load import get_default_finishing_layers
from exporters.dxf_sketch_exporter import export_sketches_to_dxf_bytes
from exporters.report_figures import (
    render_beam_elevation_png,
    render_column_nm_png,
    render_frame_moment_envelope_png,
    render_structural_plan_png,
)
from exporters.word_report_exporter import (
    export_analysis_audit_word_bytes,
    export_report_to_word_bytes,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.components.model_3d_viewer import plot_building_3d_model
from ui.components.rebar_drawings_2d import plot_continuous_beam_longitudinal_2d
from utils.plotting import plot_story_framing_plan


def _build_solved_project_with_beams():
    info = ProjectInfo()
    info.ensure_story_layouts()
    layers = get_default_finishing_layers()
    full_res = analyze_full_building(info=info, finishing_layers=layers, include_wind=True, use_wall_layout=True)

    results = ProjectResults()
    designed = []
    for b_env in full_res.all_beam_envelopes:
        d = design_beam(
            beam_id=b_env.member_id,
            story_name=b_env.story_name,
            span_m=b_env.span_m,
            b_mm=b_env.b_mm,
            h_mm=b_env.h_mm,
            M_left_neg_kNm=b_env.M_left_neg_kNm,
            M_mid_pos_kNm=b_env.M_mid_pos_kNm,
            M_right_neg_kNm=b_env.M_right_neg_kNm,
            V_max_kN=b_env.V_max_kN,
            concrete_grade=info.materials.concrete_grade,
            main_rebar_grade=info.materials.main_rebar_grade,
            stirrup_rebar_grade=info.materials.stirrup_rebar_grade,
        ).to_dict()
        d["beam_type"] = getattr(b_env, "beam_type", "Dầm chính")
        d["axis_label"] = getattr(b_env, "axis_label", "")
        designed.append(d)

    apply_continuous_beam_design_rules(info, designed)
    results.beam_results = designed
    return info, layers, full_res, results


def _sample_column_record() -> dict:
    return {
        "col_id": "C1-B-T1",
        "story_name": "Tầng Trệt",
        "b_mm": 220,
        "h_mm": 300,
        "height_m": 3.8,
        "N_design_kN": 420.0,
        "M_design_kNm": 32.0,
        "Mx_max_kNm": 32.0,
        "My_max_kNm": 18.0,
        "rebar_count": 6,
        "rebar_diam_mm": 18,
        "rebar_label": "6Ø18",
        "As_total_calc_mm2": 980.0,
        "As_total_req_mm2": 1120.0,
        "As_total_prov_mm2": 1526.8,
        "mu_total_pct": 2.31,
        "stirrup_label": "Ø8a100/200",
        "slenderness_lambda": 26.5,
        "eta_factor": 1.06,
        "eccentricity_case": "Nén lệch tâm lớn",
        "overall_status": "ĐẠT",
        "note": "Mẫu kiểm thử",
    }


def test_standards_registry_2026_complete():
    info = ProjectInfo()
    rows = get_project_standards_registry(info, k_ecc=1.25)
    assert len(rows) == 17
    codes = [r["Ký hiệu"] for r in rows]
    assert codes[0] == "Thông tư 34/2026/TT-BXD"
    for required in (
        "Luật Xây dựng 135/2025/QH15",
        "Nghị định 207/2026/NĐ-CP",
        "QCVN 03:2022/BXD",
        "TCVN 13967:2024",
        "TCVN 5574:2018",
        "TCVN 2737:2023",
        "TCVN 9386-1 & 5:2025",
        "TCVN 10304:2025",
        "TCVN 9362:2012",
    ):
        assert required in codes


def test_continuous_vs_single_beam_design_and_2d_elevation():
    info, _, _, results = _build_solved_project_with_beams()
    lines = group_beam_lines(info, results.beam_results)
    cont_lines = [ln for ln in lines if ln["is_continuous"]]
    single_lines = [ln for ln in lines if not ln["is_continuous"]]

    assert len(cont_lines) >= 1, "Nhà phố chuẩn phải có tuyến dầm dọc liên tục nhiều nhịp"
    assert len(single_lines) >= 1, "Nhà phố 1 nhịp X phải có dầm đơn 1 nhịp"

    ln = cont_lines[0]
    spans = ln["spans"]
    # Kiểm tra thống nhất cốt thép chạy suốt toàn tuyến & hợp nhất gối giữa
    top_mains = {(sp["top_left"]["main_count"], sp["top_left"]["main_diam_mm"]) for sp in spans}
    bot_mains = {(sp["bot_mid"]["main_count"], sp["bot_mid"]["main_diam_mm"]) for sp in spans}
    assert len(top_mains) == 1
    assert len(bot_mains) == 1
    for k in range(1, len(spans)):
        assert spans[k - 1]["top_right"]["rebar_label"] == spans[k]["top_left"]["rebar_label"]

    fig = plot_continuous_beam_longitudinal_2d(spans, line_title=ln["axis_name"], dark_bg=True)
    assert len(fig.data) >= 3
    assert fig.layout.dragmode == "pan"


def test_beam_sls_crack_and_deflection_tcvn5574():
    info, _, _, results = _build_solved_project_with_beams()
    sample_b = results.beam_results[0]
    sls = check_beam_sls_tcvn5574(
        sample_b,
        concrete_grade=info.materials.concrete_grade,
        main_rebar_grade=info.materials.main_rebar_grade,
    )
    assert sls["mid"]["M_crc_kNm"] > 0.0
    assert sls["f_allow_mm"] > 0.0
    assert sls["f_long_mm"] >= 0.0
    assert sls["a_crc_long_max_mm"] >= 0.0
    assert "TTGH2" in sls["memo_md"]


def test_column_biaxial_bending_and_nm_interaction_plot():
    info = ProjectInfo()
    col_rec = _sample_column_record()
    bx = check_column_biaxial_tcvn5574(col_rec, info.materials.concrete_grade, info.materials.main_rebar_grade)

    assert bx["N_u0_kN"] > bx["N_d_kN"]
    assert bx["Mux_N_kNm"] > 0.0
    assert bx["Muy_N_kNm"] > 0.0
    assert 0.0 < bx["dc_bresler"] < 1.5
    assert bx["ok"] is True

    fig = plot_column_nm_interaction_2d(bx, dark_bg=True)
    assert len(fig.data) >= 4
    assert fig.layout.dragmode == "pan"


def test_fem_audit_hand_checks_and_standalone_audit_docx():
    info, _, full_res, _ = _build_solved_project_with_beams()
    bundle = next(iter(full_res.frame_bundles.values()))

    n_rows = build_nodes_audit_rows(bundle, "ULS-1")
    m_rows = build_members_audit_rows(bundle, "ULS-1")
    assert len(n_rows) == len(bundle.nodes)
    assert len(m_rows) == len(bundle.members)

    bhc = build_beam_hand_check(bundle, combo_code="ULS-1")
    chc = build_column_hand_check(bundle)
    jhc = build_joint_hand_check(bundle, combo_code="ULS-1")
    assert bhc["ok"] is True
    assert chc["ok"] is True
    assert jhc["ok"] is True

    memo = build_comprehensive_analysis_memo(info, bundle, full_building=full_res)
    assert "1. **Cơ sở lý thuyết FEM 2D" in memo
    assert "Bài toán 4.1" in memo
    assert "Bài toán 4.2" in memo
    assert "Bài toán 4.3" in memo

    docx_bytes = export_analysis_audit_word_bytes(info, bundle, full_building=full_res)
    doc = Document(io.BytesIO(docx_bytes))
    assert len(doc.tables) >= 4
    assert len(doc.paragraphs) >= 10


def test_boq_bbs_sync_cost_estimate_scenarios_and_excel():
    info, _, _, results = _build_solved_project_with_beams()
    results.column_results = [_sample_column_record()]

    cfg = BOQSettings()
    report = aggregate_project_boq(info, results, cfg)
    sync_res = sync_boq_report_with_bbs(info, results, report, cfg)

    assert sync_res["synced"] is True
    assert sync_res["n_marks"] > 0
    assert report.kpi["total_rebar_gross_kg"] == sync_res["new_bbs_purchase_kg"]
    assert results.boq_summary.total_rebar_kg == sync_res["new_bbs_purchase_kg"]

    from exporters.excel_boq_exporter import export_boq_to_excel_bytes
    boq_xl_bytes = export_boq_to_excel_bytes(info, report)
    assert len(boq_xl_bytes) > 1000

    prices = get_default_unit_prices(info)
    cost = calc_structural_cost_estimate(info, report, prices)
    assert cost["total_vnd"] > 0
    assert cost["cost_per_m2_vnd"] > 0

    pa1 = build_scenario_snapshot("PA1: B25 Cọc ép", info, report, cost)
    pa2 = build_scenario_snapshot("PA2: B30 Cọc ép", info, report, cost)
    xlsx_bytes = export_cost_estimate_excel_bytes(info, cost, [pa1, pa2])
    wb = load_workbook(io.BytesIO(xlsx_bytes))
    assert "1_KhaiToan_KetCau" in wb.sheetnames
    assert "2_SoSanh_PhuongAn" in wb.sheetnames


def test_building_3d_bim_lite_viewer():
    info = ProjectInfo()
    info.ensure_story_layouts()
    fig = plot_building_3d_model(info, dark_bg=True)
    mesh_traces = [tr for tr in fig.data if tr.type == "mesh3d"]
    assert len(mesh_traces) >= 4


def test_dxf_pro_export_has_titleblock_dims_and_layers():
    info, _, _, results = _build_solved_project_with_beams()
    results.column_results = [_sample_column_record()]
    dxf_bytes = export_sketches_to_dxf_bytes(info, results)

    doc = ezdxf.read(io.StringIO(dxf_bytes.decode("utf-8")))
    for layer_name in ("GRID", "CONCRETE", "REBAR", "REBAR_EXTRA", "DIM", "TITLEBLOCK"):
        assert layer_name in doc.layers

    texts = [e.dxf.text for e in doc.modelspace().query("TEXT")]
    assert any("NGUYEN GIA" in t for t in texts)
    assert any("MAT CAT DOC" in t for t in texts)


def test_word_report_embeds_png_figures_and_2026_standards():
    info, layers, full_res, results = _build_solved_project_with_beams()
    col_rec = _sample_column_record()
    results.column_results = [col_rec]
    bundle = next(iter(full_res.frame_bundles.values()))

    for png in (
        render_structural_plan_png(info),
        render_frame_moment_envelope_png(bundle),
        render_beam_elevation_png(info, results.beam_results),
        render_column_nm_png(info, col_rec),
    ):
        assert png is not None and png.startswith(b"\x89PNG")

    report = aggregate_project_boq(info, results, BOQSettings())
    docx_bytes = export_report_to_word_bytes(
        info=info,
        results=results,
        boq_report=report,
        frame_bundle=bundle,
        finishing_layers=layers,
        building_analysis=full_res,
    )
    doc = Document(io.BytesIO(docx_bytes))
    assert len(doc.inline_shapes) >= 4
    all_tbl_text = " ".join(c.text for t in doc.tables for row in t.rows for c in row.cells)
    assert "Thông tư 34/2026/TT-BXD" in all_tbl_text


def test_cad_framing_plan_outside_beam_labels_and_highlights():
    info = ProjectInfo()
    info.ensure_story_layouts()
    fig = plot_story_framing_plan(
        info,
        story_index=1,
        dark_bg=True,
        show_beam_labels=True,
        highlight_col_axes={"1-A"},
        highlight_stairwell=True,
    )
    assert fig.layout.dragmode == "pan"
    shifted_annots = [a for a in fig.layout.annotations if (getattr(a, "xshift", 0) or getattr(a, "yshift", 0))]
    assert len(shifted_annots) >= 1
    trace_names = [tr.name for tr in fig.data if tr.name]
    assert "✨ Cột đang soi" in trace_names


def test_foundation_settlement_and_strap_beam():
    from core.design.foundation_settlement_eccentric import (
        boussinesq_k0_center,
        calc_foundation_settlement_tcvn9362,
        design_eccentric_footing_and_strap_beam,
        plot_settlement_stress_profile_2d,
    )

    assert abs(boussinesq_k0_center(2.0, 2.0, 1.0) - 0.701) < 0.005
    assert abs(boussinesq_k0_center(2.0, 2.0, 2.0) - 0.336) < 0.005

    info = ProjectInfo()
    info.ensure_story_layouts()
    sample_f = {
        "foundation_id": "M1",
        "axis_id": "1-A",
        "foundation_type": "Móng đơn",
        "N_std_kN": 320.0,
        "N_design_kN": 390.0,
        "M_design_kNm": 18.0,
        "L_m": 1.8,
        "B_m": 1.6,
        "H_m": 0.5,
        "Df_m": 1.5,
        "R0_allow_kPa": 160.0,
    }
    settle = calc_foundation_settlement_tcvn9362(info, sample_f, s_allow_mm=80.0)
    assert settle["Ha_m"] > 0.0
    assert settle["S_total_mm"] > 0.0
    assert len(settle["layer_rows"]) >= 2
    fig_s = plot_settlement_stress_profile_2d(settle, dark_bg=True)
    assert len(fig_s.data) >= 3

    strap = design_eccentric_footing_and_strap_beam(
        info=info,
        found_rec=sample_f,
        eccentricity_m=0.55,
        strap_span_m=4.5,
        strap_b_mm=250,
        strap_h_mm=550,
    )
    assert strap["M_strap_top_kNm"] > 200.0
    assert strap["R_A_des_kN"] > sample_f["N_design_kN"]
    assert strap["dN_inner_des_kN"] > 0.0
    assert "Ø" in strap["top_rebar_label"]
    assert strap["strap_ok"] is True


def test_five_stair_types_and_pile_cap_full_cage():
    from core.design.foundation_design import design_pile_cap
    from core.design.stair_design import STAIR_TYPE_OPTIONS, design_staircase
    from core.rebar_bbs_generator import generate_project_bbs_items
    from ui.components.rebar_drawings_2d import (
        plot_foundation_detail_2d,
        plot_stair_plan_schematic_2d,
        plot_stair_section_2d,
    )

    info = ProjectInfo()
    info.ensure_story_layouts()

    for st_code in STAIR_TYPE_OPTIONS.keys():
        res_st = design_staircase(
            stair_id=f"ST-{st_code}",
            story_name="Tầng 1 -> 2",
            story_height_m=3.4,
            total_steps=21,
            step_tread_mm=260.0,
            flight_width_m=1.05,
            landing_width_m=1.10,
            stairwell_width_m=2.40,
            waist_thickness_mm=140 if st_code == "1_ve_thang" else 120,
            concrete_grade="B25",
            slab_rebar_grade="CB300-V",
            main_rebar_grade="CB400-V",
            stirrup_rebar_grade="CB240-T",
            stair_type_code=st_code,
        )
        d_st = res_st.to_dict()
        assert d_st["stair_type_code"] == st_code
        assert d_st["M_span_kNm_m"] > 0.0
        if st_code in ("1_ve_thang", "thang_tron", "thang_xoan_oc"):
            assert d_st["has_landing_beam"] is False
            assert d_st["num_flights"] == 1
        elif st_code == "3_ve_chu_U":
            assert d_st["num_flights"] == 3
            assert d_st["num_landings"] == 2
        fig_p = plot_stair_plan_schematic_2d(info, d_st, dark_bg=True)
        fig_s = plot_stair_section_2d(info, d_st, dark_bg=True)
        assert len(fig_s.data) >= 3
        assert fig_p.layout.dragmode == "pan"

    cap = design_pile_cap(
        foundation_id="DC-1",
        axis_id="1-A",
        N_std_kN=520.0,
        N_design_kN=630.0,
        M_design_kNm=28.0,
        col_b_mm=250,
        col_h_mm=300,
        pile_section_mm=250,
        pile_capacity_kN=350.0,
        Df_m=1.6,
        concrete_grade="B25",
        rebar_grade="CB400-V",
    ).to_dict()

    assert cap["has_top_cage"] is True
    assert "Ø" in cap["top_rebar_x_label"]
    assert "Ø" in cap["top_rebar_y_label"]
    assert cap["side_hoop_layers"] >= 1
    assert cap["pile_dowel_count_per_pile"] == 4
    assert cap["chair_bar_count"] >= 4

    fig_fp, fig_fs = plot_foundation_detail_2d(info, cap, dark_bg=True)
    sec_names = [tr.name for tr in fig_fs.data if tr.name]
    assert any("Rọ thép lớp trên" in n for n in sec_names)
    assert any("Đai hông" in n for n in sec_names)
    assert any("Râu đầu cọc" in n for n in sec_names)
    assert any("Chân chó" in n for n in sec_names)

    results = ProjectResults()
    results.foundation_results = [cap]
    bbs = generate_project_bbs_items(info, results)
    pos_notes = " | ".join(it.position_note for it in bbs)
    assert "Rọ thép lớp trên phương X" in pos_notes
    assert "Đai vòng mặt bên" in pos_notes
    assert "Thép râu đầu cọc" in pos_notes
    assert "Chân chó kê lưới thép lớp trên" in pos_notes


def test_stair_type_sync_tab1_cad_plan_and_dxf():
    from core.design.stair_design import STAIR_TYPE_OPTIONS

    info = ProjectInfo()
    info.ensure_story_layouts()
    info.stairwell.enabled = True
    info.stairwell.bay_ix = 0
    info.stairwell.bay_iy = 1

    # Kiểm thử tương thích ngược khi đọc JSON cũ không có stair_type_code
    old_dict = info.to_dict()
    old_dict["stairwell"].pop("stair_type_code", None)
    restored = ProjectInfo.from_dict(old_dict)
    assert restored.stairwell.stair_type_code == "2_ve_chu_U"

    # Kiểm thử vẽ đủ 5 dạng thang trên Mặt bằng CAD 2D & DXF (cả phương Y và X)
    for st_code in STAIR_TYPE_OPTIONS.keys():
        info.stairwell.stair_type_code = st_code
        for direction in ("Y", "X"):
            info.stairwell.span_direction = direction
            fig = plot_story_framing_plan(info, story_index=0, dark_bg=True, highlight_stairwell=True)
            annot_txt = " ".join(str(a.text) for a in fig.layout.annotations)
            assert "THANG" in annot_txt
        dxf_bytes = export_sketches_to_dxf_bytes(info, ProjectResults())
        assert len(dxf_bytes) > 1000


def test_stairwell_plan_loads_all_five_types():
    from core.design.stair_design import STAIR_TYPE_OPTIONS, calc_stairwell_plan_loads

    info = ProjectInfo()
    info.ensure_story_layouts()
    info.stairwell.enabled = True
    info.stairwell.bay_ix = 0
    info.stairwell.bay_iy = 1

    for st_code in STAIR_TYPE_OPTIONS.keys():
        info.stairwell.stair_type_code = st_code
        ld = calc_stairwell_plan_loads(info, story_index=0)
        assert ld["P_std_kN"] > 0.0
        assert ld["P_des_kN"] > ld["P_std_kN"]
        assert ld["gd_eq_kN_m2"] > 0.0
        if st_code == "1_ve_thang":
            assert ld["n_dcn"] == 0
            assert ld["A_landing_m2"] == 0.0
        elif st_code == "3_ve_chu_U":
            assert ld["n_dcn"] == 2


def test_five_stair_types_sync_load_transfer_and_fem():
    from core.analysis.load_transfer import build_full_load_transfer_report
    from core.design.stair_design import STAIR_TYPE_OPTIONS, calc_stairwell_plan_loads

    layers = get_default_finishing_layers()
    totals_by_type = {}

    for st_code in STAIR_TYPE_OPTIONS.keys():
        info = ProjectInfo()
        info.ensure_story_layouts()
        info.stairwell.enabled = True
        info.stairwell.bay_ix = 0
        info.stairwell.bay_iy = 1
        info.stairwell.span_direction = "Y"
        info.stairwell.stair_type_code = st_code

        # 1. Truyền tải 4 cấp (Tab 2) phải bảo toàn 100%
        lt = build_full_load_transfer_report(info, finishing_layers=layers)
        assert lt.balance_ok is True

        # 2. Tổng tải ô thang tại Tầng Trệt ở Tab 1 phải khớp tuyệt đối với dòng Cầu thang ở Tab 2
        st_tab1 = calc_stairwell_plan_loads(info, story_index=0)
        st_tab2 = next(s for s in lt.slab_items if s.story_index == 0 and s.sub_type == "Cầu thang")
        assert abs(st_tab1["P_std_kN"] - st_tab2.total_std_kN) <= 0.2
        assert abs(st_tab1["P_des_kN"] - st_tab2.total_des_kN) <= 0.2
        totals_by_type[st_code] = st_tab2.total_des_kN

        # 3. Thang chữ L & 3 vế phải truyền tải về cả 2 phương dầm X & Y
        if st_code in ("2_ve_chu_L", "3_ve_chu_U", "3_ve_chu_U_2cn_chia_bac", "3_ve_chu_U_1cn_chia_bac", "thang_tron", "thang_xoan_oc"):
            assert st_tab2.area_to_x_edge_m2 > 0.0
            assert st_tab2.area_to_y_edge_m2 > 0.0
        else:
            assert st_tab2.area_to_x_edge_m2 > 0.0
            assert st_tab2.area_to_y_edge_m2 == 0.0

        # 4. Phân tích FEM toàn nhà (Tab 3) phải khớp Tab 2 với sai số <= 1%
        full_res = analyze_full_building(info=info, finishing_layers=layers, include_wind=True, use_wall_layout=True)
        assert full_res.lt_vs_fem_diff_pct <= 1.0

    # Các dạng thang khác nhau phải cho tổng tải trọng truyền lên công trình khác nhau rõ rệt
    assert totals_by_type["1_ve_thang"] != totals_by_type["2_ve_chu_U"]
    assert totals_by_type["ban_gap_khuc"] != totals_by_type["2_ve_chu_U"]
