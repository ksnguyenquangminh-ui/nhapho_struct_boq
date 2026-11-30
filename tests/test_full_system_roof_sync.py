"""Kiểm thử đồng bộ xuyên suốt toàn hệ thống (Tab 1 → Tab 6) cho quy ước N tầng + Tầng Mái."""

import io
from docx import Document

from core.analysis.building_analysis import analyze_full_building
from core.analysis.load_transfer import build_full_load_transfer_report
from core.boq.boq_aggregator import aggregate_project_boq
from core.design.beam_design import design_beam
from core.design.column_design import design_column
from core.design.slab_design import design_slab_panel
from core.loads.dead_live_load import get_default_finishing_layers
from core.loads.wind_load import calc_wind_loads_by_story
from core.rebar_bbs_generator import generate_project_bbs_items
from exporters.excel_boq_exporter import export_boq_to_excel_bytes
from exporters.word_report_exporter import export_report_to_word_bytes
from models.project_model import ProjectInfo, SpecialLoadItem, get_story_slab_level_name
from models.result_model import ProjectResults
from ui.pages.p1_project_setup import _resize_stories_count
from ui.pages.p4_rebar_design import _autogenerate_slabs_with_keys


def test_full_system_5_stories_plus_roof_sync_tab1_to_tab6():
    # 1. TAB 1: Nhà 5 tầng -> Tầng 1..5 + Tầng Mái
    info = ProjectInfo(project_name="Nhà phố 5 tầng Đồng bộ Tầng Mái")
    _resize_stories_count(info, 5)
    info.ensure_story_layouts(force_reset=False)
    assert info.num_stories == 5
    lvl_names = [get_story_slab_level_name(info.stories, i) for i in range(info.num_stories)]
    assert lvl_names == ["Tầng 2", "Tầng 3", "Tầng 4", "Tầng 5", "Tầng Mái"]

    # Thêm tải đặc biệt bồn nước 22 kN trên Tầng Mái (story_index = 4)
    info.special_loads.append(
        SpecialLoadItem(
            load_id="SP-ROOF-1",
            name="Bồn nước Inox 2000L",
            story_index=info.num_stories - 1,
            bay_key="0-0",
            gk_kN=22.0,
            qk_kN=0.0,
        )
    )

    # 2. TAB 2: Truyền tải 4 cấp & Tải trọng Gió bao phủ đủ lên tới Tầng Mái
    layers = get_default_finishing_layers()
    lt_rep = build_full_load_transfer_report(info, finishing_layers=layers)
    roof_lt_slabs = [s for s in lt_rep.slab_items if s.story_index == info.num_stories - 1]
    assert len(roof_lt_slabs) > 0
    assert abs(lt_rep.balance_err_des_kN) < 1e-2

    wind_rows = calc_wind_loads_by_story(info, direction="X")
    assert len(wind_rows) == 5
    assert abs(wind_rows[-1].elevation_m - info.total_height_m) < 1e-2

    # 3. TAB 3: Giải FEM toàn công trình
    full_res = analyze_full_building(info, finishing_layers=layers)
    assert len(full_res.all_beam_envelopes) > 0
    assert len(full_res.all_column_envelopes) == len(info.grid.x_labels) * len(info.grid.y_labels) * 5

    # 4. TAB 4: Thiết kế Sàn (có riêng "Tầng Mái"), Dầm, Cột
    results = ProjectResults()
    slabs, _ = _autogenerate_slabs_with_keys(info)
    assert any(p.story_name == "Tầng Mái" for p in slabs)
    for sp in slabs:
        sr = design_slab_panel(
            panel=sp,
            concrete_grade=info.materials.concrete_grade,
            rebar_grade=info.materials.slab_rebar_grade,
            finishing_layers=layers,
        ).to_dict()
        results.slab_results.append(sr)

    for b_env in full_res.all_beam_envelopes:
        br = design_beam(
            b_env.member_id, b_env.story_name, b_env.span_m, b_env.b_mm, b_env.h_mm,
            b_env.M_left_neg_kNm, b_env.M_mid_pos_kNm, b_env.M_right_neg_kNm, b_env.V_max_kN,
            info.materials.concrete_grade, info.materials.main_rebar_grade, info.materials.stirrup_rebar_grade,
        ).to_dict()
        br["beam_type"] = b_env.beam_type
        results.beam_results.append(br)

    for c_env in full_res.all_column_envelopes:
        _pairs_nm = getattr(c_env, "pairs_N_M", None) or [
            (float(getattr(c_env, "N_max_kN", 0.0)), float(getattr(c_env, "M_max_kNm", 0.0)))
        ]
        cr = design_column(
            col_id=c_env.member_id,
            story_name=c_env.story_name,
            height_m=float(getattr(c_env, "height_m", getattr(c_env, "length_m", 3.4))),
            b_mm=c_env.b_mm,
            h_mm=c_env.h_mm,
            pairs_N_M=_pairs_nm,
            concrete_grade=info.materials.concrete_grade,
            main_rebar_grade=info.materials.main_rebar_grade,
        ).to_dict()
        cr["axis_label"] = c_env.axis_label
        results.column_results.append(cr)

    # 5. TAB 5: BOQ phải có riêng hàng "Tầng Mái" và khớp bảo toàn tổng bê tông/thép/ván khuôn
    boq1 = aggregate_project_boq(info, results)
    lvl_labels = [row["Hạng mục / Tầng"] for row in boq1.story_summary_table]
    assert "Tầng Mái" in lvl_labels
    sum_c = round(sum(row["Bê tông (m³)"] for row in boq1.story_summary_table), 2)
    assert abs(sum_c - boq1.kpi["total_concrete_gross_m3"]) <= 0.15

    # Chứng minh BOQ đọc đúng kết quả thép Sàn Tầng Mái từ Bước 4 (tăng thép sàn mái -> tổng thép BOQ phải tăng)
    base_rebar = boq1.kpi["total_rebar_gross_kg"]
    def _bump_slab_rebar(obj):
        if isinstance(obj, dict):
            for k, v in list(obj.items()):
                kl = str(k).lower()
                if isinstance(v, str) and ("Ø" in v or "ø" in v or "d" in v.lower()) and "a" in v.lower():
                    obj[k] = "Ø12a100"
                elif isinstance(v, (int, float)) and kl in ("d_mm", "diam_mm", "diameter_mm", "bar_d_mm", "chosen_d_mm", "d"):
                    obj[k] = 12
                elif isinstance(v, (int, float)) and kl in ("s_mm", "a_mm", "spacing_mm", "chosen_s_mm", "spacing", "a"):
                    obj[k] = 100
                elif isinstance(v, (dict, list)):
                    _bump_slab_rebar(v)
        elif isinstance(obj, list):
            for it in obj:
                _bump_slab_rebar(it)

    for sr in results.slab_results:
        if sr["story_name"] == "Tầng Mái":
            _bump_slab_rebar(sr)
    boq2 = aggregate_project_boq(info, results)
    assert boq2.kpi["total_rebar_gross_kg"] > base_rebar

    # BBS phải sinh đủ thanh thép cho Sàn Tầng Mái
    bbs_items = generate_project_bbs_items(info, results)
    assert any("Tầng Mái" in f"{getattr(it, 'element_name', '')} {getattr(it, 'story_name', '')} {getattr(it, 'location', '')}" for it in bbs_items)

    # 6. TAB 6: Xuất Word & Excel đồng bộ Tầng Mái
    first_bundle = next(iter(full_res.frame_bundles.values()))
    docx_bytes = export_report_to_word_bytes(info, results, frame_bundle=first_bundle, building_analysis=full_res, boq_report=boq2)
    doc = Document(io.BytesIO(docx_bytes))
    tbl_txt = "\n".join(cell.text for tbl in doc.tables for row in tbl.rows for cell in row.cells)
    assert "Tầng Mái" in tbl_txt

    xlsx_bytes = export_boq_to_excel_bytes(info, boq2)
    assert len(xlsx_bytes) > 5000
