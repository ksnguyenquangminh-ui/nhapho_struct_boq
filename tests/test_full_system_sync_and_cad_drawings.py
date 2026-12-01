"""Kiểm toán toàn diện Đợt 2 (Mục 4 & Mục 5):
- Bản vẽ cốt thép 2D (Dầm, Cột, Sàn, Móng, Giằng móng, Cầu thang) đúng chuẩn CAD/TCVN và khớp cao trình Tầng 2..Tầng Mái.
- Bản vẽ AutoCAD DXF đủ layer/lineweight TCVN, Mặt bằng Giằng móng Tầng 1, Mặt bằng Thép Sàn, Ghi chú kỹ thuật chung & BBS.
- Kiểm toán đồng bộ toàn tuyến Tab 1 -> Tab 2 -> Tab 3 -> Tab 4 -> Tab 5 -> Tab 6 (QA/QC + Excel + Word + DXF).
"""

import io
import ezdxf

from core.analysis.building_analysis import analyze_full_building
from core.analysis.load_transfer import build_full_load_transfer_report
from core.boq import BOQSettings
from core.boq.bbs_cost_sync import (
    calc_structural_cost_estimate,
    get_default_unit_prices,
    sync_boq_report_with_bbs,
)
from core.boq.boq_aggregator import aggregate_project_boq
from core.design.beam_design import design_beam
from core.design.column_design import design_column
from core.design.foundation_design import design_pile_cap
from models.geometry_model import SlabPanel
from core.design.slab_design import design_slab_panel
from core.design.stair_design import design_staircase
from core.qa_qc_gatekeeper import evaluate_project_qa_qc
from exporters.dxf_sketch_exporter import export_sketches_to_dxf_bytes
from models.project_model import ProjectInfo, get_story_slab_level_name
from models.result_model import ProjectResults
from ui.components.rebar_drawings_2d import (
    plot_beam_longitudinal_2d,
    plot_column_elevation_2d,
    plot_foundation_detail_2d,
    plot_slab_rebar_plan_2d,
    plot_stair_section_2d,
)
from ui.pages.p4_rebar_design import design_neck_columns_and_tie_beams
from utils.plotting import plot_beam_section, plot_column_section


def _build_full_synced_project() -> tuple[ProjectInfo, ProjectResults, object, object]:
    info = ProjectInfo()
    info.soil.foundation_type = "Móng cọc ép"
    info.soil.foundation_neck_height_m = 1.0
    info.soil.tie_beam_enabled = True
    info.soil.tie_beam_b_mm = 250
    info.soil.tie_beam_h_mm = 400
    info.soil.tie_beam_wall_load_kN_m = 5.0
    info.soil.tie_beam_rebar_count = 6
    info.soil.tie_beam_rebar_diam_mm = 18
    info.ensure_story_layouts(force_reset=True)

    lt = build_full_load_transfer_report(info)
    assert lt.balance_ok is True and lt.balance_err_des_kN <= 0.1

    full = analyze_full_building(info, include_wind=True, use_wall_layout=True)
    assert full.lt_vs_fem_diff_pct < 0.1

    results = ProjectResults()
    # Sàn theo đúng quy ước Tầng 2..Tầng Mái
    for s_idx, st_cfg in enumerate(info.stories):
        lvl = get_story_slab_level_name(info.stories, s_idx)
        panel = SlabPanel(
            id="S1",
            story_name=lvl,
            lx_m=float(info.grid.x_spans_m[0]),
            ly_m=float(info.grid.y_spans_m[0]),
            thickness_mm=int(info.preliminary.slab_h_mm),
        )
        sr = design_slab_panel(
            panel=panel,
            concrete_grade=info.materials.concrete_grade,
            rebar_grade=info.materials.slab_rebar_grade,
        ).to_dict()
        results.slab_results.append(sr)

    # Dầm & Cột mẫu từ FEM
    for bm in full.all_beam_envelopes[:4]:
        d_b = design_beam(
            beam_id=bm.member_id,
            story_name=bm.story_name,
            span_m=bm.span_m,
            b_mm=bm.b_mm,
            h_mm=bm.h_mm,
            M_left_neg_kNm=bm.M_left_neg_kNm,
            M_mid_pos_kNm=bm.M_mid_pos_kNm,
            M_right_neg_kNm=bm.M_right_neg_kNm,
            V_max_kN=bm.V_max_kN,
            concrete_grade=info.materials.concrete_grade,
            main_rebar_grade=info.materials.main_rebar_grade,
            stirrup_rebar_grade=info.materials.stirrup_rebar_grade,
        ).to_dict()
        d_b["beam_type"] = bm.beam_type
        d_b["axis_label"] = bm.axis_label
        results.beam_results.append(d_b)

    for col in full.all_column_envelopes[:4]:
        d_c = design_column(
            col_id=col.member_id,
            story_name=col.story_name,
            height_m=col.height_m,
            b_mm=col.b_mm,
            h_mm=col.h_mm,
            pairs_N_M=[(col.N_max_kN, col.M_corr_Nmax_kNm), (col.N_corr_Mmax_kN, col.M_max_kNm)],
            concrete_grade=info.materials.concrete_grade,
            main_rebar_grade=info.materials.main_rebar_grade,
        ).to_dict()
        d_c["axis_label"] = col.axis_label
        results.column_results.append(d_c)

    # Cổ móng & Giằng móng
    nk_res, dk_res = design_neck_columns_and_tie_beams(info, full, results.column_results, psi_val=0.8)
    results.neck_column_results = nk_res
    results.tie_beam_results = dk_res

    # Móng cọc ép
    sup0 = full.all_support_envelopes[0]
    f0 = design_pile_cap(
        foundation_id=f"DC-{sup0.axis_label}",
        axis_id=sup0.axis_label,
        N_std_kN=max(250.0, sup0.N_std_kN),
        N_design_kN=max(320.0, sup0.N_max_kN),
        M_design_kNm=max(10.0, sup0.M_max_kNm),
        col_b_mm=200,
        col_h_mm=300,
        pile_section_mm=int(info.soil.pile_section_mm),
        pile_capacity_kN=float(info.soil.pile_capacity_kN),
        Df_m=float(getattr(info.soil, "embedment_depth_m", 1.5)),
        concrete_grade=info.materials.concrete_grade,
        rebar_grade=info.materials.main_rebar_grade,
    ).to_dict()
    results.foundation_results.append(f0)

    # Cầu thang
    st0 = design_staircase(
        stair_id="CT-1",
        story_name=info.stories[0].name,
        story_height_m=info.stories[0].height_m,
        total_steps=info.stairwell.num_steps,
        step_tread_mm=info.stairwell.tread_mm,
        flight_width_m=info.stairwell.flight_width_m,
        landing_width_m=info.stairwell.landing_width_m,
        stairwell_width_m=info.stairwell.width_m,
        waist_thickness_mm=info.stairwell.waist_mm,
        concrete_grade=info.materials.concrete_grade,
        slab_rebar_grade=info.materials.slab_rebar_grade,
        main_rebar_grade=info.materials.main_rebar_grade,
        stirrup_rebar_grade=info.materials.stirrup_rebar_grade,
    ).to_dict()
    results.stair_results.append(st0)

    return info, results, lt, full


def test_cad_2d_drawings_all_elements_and_slab_level_sync():
    info, results, _, _ = _build_full_synced_project()

    # 1. Dầm (mặt cắt dọc & mặt cắt ngang chuẩn CAD 45° + số hiệu thanh thép)
    fig_bl = plot_beam_longitudinal_2d(results.beam_results[0], dark_bg=False)
    assert len(fig_bl.layout.shapes) > 10
    assert any("①" in str(a.text or "") for a in fig_bl.layout.annotations)

    fig_bs = plot_beam_section("DC-1", 250, 750, 2, 20, 2, 18, 2, 20, 1, 18, "Ø8a100/200", "MC 1-1")
    assert any("⑥ Thép giá hông" in str(tr.name or "") for tr in fig_bs.data)
    assert any("Móc 135°" in str(a.text or "") for a in fig_bs.layout.annotations)

    # 2. Cột (mặt cắt dọc + mặt cắt ngang 6 thanh có đai C nhánh phụ)
    fig_ce = plot_column_elevation_2d(results.column_results[0], story_height_m=3.8, dark_bg=False)
    assert any("② Đai dày" in str(a.text or "") for a in fig_ce.layout.annotations)
    fig_cs = plot_column_section("C1-A", 250, 400, 6, 18, "Ø8a100/200")
    assert any("Đai C" in str(tr.name or "") for tr in fig_cs.data)

    # 3. Bản sàn: PHẢI khớp đúng tầng Dầm-Sàn Tầng 2 & Tầng Mái (không còn lệch tầng!)
    fig_sl0 = plot_slab_rebar_plan_2d(info, results.slab_results, story_idx=0, dark_bg=False)
    assert "Tầng 2" in str(fig_sl0.layout.title.text or "")
    assert any("S1" in str(a.text or "") for a in fig_sl0.layout.annotations)

    fig_sl_roof = plot_slab_rebar_plan_2d(info, results.slab_results, story_idx=len(info.stories) - 1, dark_bg=False)
    assert "Tầng Mái" in str(fig_sl_roof.layout.title.text or "")

    # 4. Cầu thang & Móng (Móng có vẽ đầu Giằng móng ±0.000)
    fig_st = plot_stair_section_2d(info, results.stair_results[0], dark_bg=False)
    assert any("±0.000" in str(a.text or "") for a in fig_st.layout.annotations)

    fig_fp, fig_fs = plot_foundation_detail_2d(info, results.foundation_results[0], dark_bg=False)
    assert any("L =" in str(a.text or "") for a in fig_fp.layout.annotations)
    assert any("Giằng móng 250×400" in str(tr.name or "") for tr in fig_fs.data)


def test_dxf_export_and_full_pipeline_sync_t1_to_t6():
    info, results, lt, full = _build_full_synced_project()
    cfg = BOQSettings(
        tie_beam_b_mm=info.soil.tie_beam_b_mm,
        tie_beam_h_mm=info.soil.tie_beam_h_mm,
        tie_beam_rebar_count=info.soil.tie_beam_rebar_count,
        tie_beam_rebar_diam_mm=info.soil.tie_beam_rebar_diam_mm,
    )

    # BOQ + BBS + Khái toán chi tiết đồng bộ 100%
    rep = aggregate_project_boq(info, results, cfg)
    sync_info = sync_boq_report_with_bbs(info, results, rep, cfg)
    assert sync_info["synced"] is True

    prices = get_default_unit_prices(info, report=rep, use_saved_defaults=False)
    cost = calc_structural_cost_estimate(info, rep, prices)
    assert cost["total_vnd"] > 0

    # QA/QC Gatekeeper đánh giá đủ 8 tiêu chí TCVN
    qa = evaluate_project_qa_qc(info, results, full_res=full)
    assert qa["total_count"] == 8

    # Xuất AutoCAD DXF và kiểm tra đầy đủ layer + hạng mục mới
    dxf_bytes = export_sketches_to_dxf_bytes(info, results, boq_settings=cfg)
    doc = ezdxf.read(io.StringIO(dxf_bytes.decode("utf-8")))
    for lay in ("GRID", "CONCRETE", "TIE_BEAM", "SLAB_REBAR", "REBAR", "REBAR_EXTRA", "STIRRUP", "CALLOUT", "DIM", "TITLEBLOCK"):
        assert lay in doc.layers

    all_texts = [e.dxf.text for e in doc.modelspace().query("TEXT")]
    joined = "\n".join(all_texts)
    assert "MAT BANG TANG 1 - HE GIANG MONG / DA KIENG" in joined
    assert "MAT BANG BO TRI COT THEP SAN DIEN HINH" in joined
    assert "GIANG MONG / DA KIENG 250x400" in joined
    assert "GHI CHU KY THUAT THI CONG KET CAU BTCT" in joined
