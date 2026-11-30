"""Unit test kiểm chứng trọn bộ Nâng cấp V2 (Đợt 1 + Đợt 2)."""

import io

from docx import Document

from core.analysis.beam_analysis import FrameBuildConfig, analyze_townhouse_frame
from core.boq.boq_aggregator import aggregate_project_boq
from core.design.beam_design import design_beam
from core.design.column_design import design_column
from core.design.foundation_design import design_pile_cap
from core.design.preliminary_sizing import calc_preliminary_sizing
from core.design.slab_design import design_slab_panel
from exporters.word_report_exporter import export_report_to_word_bytes
from models.geometry_model import SlabPanel
from models.project_model import ProjectInfo, get_story_slab_level_name, generate_default_walls
from models.result_model import ProjectResults
from utils.calc_notes import (
    build_beam_calc_memo,
    build_column_calc_memo,
    build_foundation_calc_memo,
    build_frame_calc_memo,
    build_slab_calc_memo,
)
from utils.plotting import (
    plot_beam_envelope_chart,
    plot_column_envelope_chart,
    plot_frame_envelope_diagram,
    plot_frame_geometry_preview,
    plot_grid_and_walls_plan,
)


def test_wall_layout_affects_frame_loads():
    """Kiểm chứng bỏ tường trên dầm làm giảm rõ rệt mô men, lực cắt và lực dọc so với xây tường 200mm."""
    info_heavy = ProjectInfo()
    info_heavy.walls = generate_default_walls(info_heavy.grid)
    for w in info_heavy.walls:
        w.thickness_mm = 200
        w.opening_ratio = 0.0

    info_empty = ProjectInfo()
    info_empty.walls = generate_default_walls(info_empty.grid)
    for w in info_empty.walls:
        w.thickness_mm = 0

    # Tắt tải gió để cô lập chính xác ảnh hưởng tải đứng của sơ đồ tường xây
    b_heavy = analyze_townhouse_frame(
        info_heavy, FrameBuildConfig(direction="X", axis_index=1, include_wind=False)
    )
    b_empty = analyze_townhouse_frame(
        info_empty, FrameBuildConfig(direction="X", axis_index=1, include_wind=False)
    )

    m_heavy = max(b.M_mid_pos_kNm for b in b_heavy.beam_envelopes)
    m_empty = max(b.M_mid_pos_kNm for b in b_empty.beam_envelopes)
    v_heavy = max(b.V_max_kN for b in b_heavy.beam_envelopes)
    v_empty = max(b.V_max_kN for b in b_empty.beam_envelopes)
    n_heavy = max(r.N_max_kN for r in b_heavy.support_envelopes)
    n_empty = max(r.N_max_kN for r in b_empty.support_envelopes)

    assert m_heavy > m_empty * 1.25
    assert v_heavy > v_empty * 1.25
    assert n_heavy > n_empty * 1.20


def test_preliminary_sizing_returns_valid_sections():
    info = ProjectInfo()
    info.walls = generate_default_walls(info.grid)
    rep = calc_preliminary_sizing(info)
    assert rep.suggested_config.slab_h_mm >= 100
    assert rep.suggested_config.main_beam_h_mm >= 300
    assert rep.suggested_config.col_b_mm >= 200
    assert len(rep.items) == 5
    assert all(len(it.calc_memo) > 20 for it in rep.items)


def test_high_contrast_plan_plot_properties():
    info = ProjectInfo()
    info.walls = generate_default_walls(info.grid)
    fig = plot_grid_and_walls_plan(info)
    assert fig.layout.paper_bgcolor == "#FFFFFF"
    assert fig.layout.plot_bgcolor == "#F8FAFC"


def test_frame_preview_and_envelope_charts():
    info = ProjectInfo()
    info.walls = generate_default_walls(info.grid)
    bundle = analyze_townhouse_frame(info, FrameBuildConfig(direction="X", axis_index=1))

    fig_pre = plot_frame_geometry_preview(info, "X", 1, 200, 400, 200, 300)
    fig_env_m = plot_frame_envelope_diagram(bundle, "M")
    fig_beam_env = plot_beam_envelope_chart(bundle, info.stories[0].name)
    fig_col_env = plot_column_envelope_chart(bundle)

    for fig in (fig_pre, fig_env_m, fig_beam_env, fig_col_env):
        assert fig.layout.paper_bgcolor == "#FFFFFF"
        assert len(fig.data) >= 2


def test_detailed_calc_memos_and_word_v2_export():
    info = ProjectInfo(project_name="Nhà phố V2 Kiểm thử")
    info.walls = generate_default_walls(info.grid)
    bundle = analyze_townhouse_frame(info, FrameBuildConfig())

    results = ProjectResults()
    results.slab_results = [
        design_slab_panel(SlabPanel("S1", "Lầu 1", 4.0, 4.5, 120), "B25", "CB300-V").to_dict()
    ]
    results.beam_results = [
        design_beam("D1-T1", "Lầu 1", 4.5, 200, 400, 70.0, 50.0, 70.0, 90.0, "B25", "CB400-V", "CB240-T").to_dict()
    ]
    results.column_results = [
        design_column("C1-T1", "Tầng Trệt", 3.8, 200, 300, [(600.0, 35.0)], "B25", "CB400-V").to_dict()
    ]
    results.foundation_results = [
        design_pile_cap("DC1", "1-A", 550.0, 660.0, 30.0, 200, 300, 250, 400.0, 1.5, "B25", "CB400-V").to_dict()
    ]
    boq = aggregate_project_boq(info, results)

    assert "FEM 2D" in build_frame_calc_memo(info, bundle)
    assert "TCVN 5574:2018" in build_slab_calc_memo(info, results.slab_results[0])
    assert "0.3 R_b b h_0" in build_beam_calc_memo(info, results.beam_results[0])
    assert "N / (R_b b h)" in build_column_calc_memo(info, results.column_results[0])
    assert "TCVN 10304:2025" in build_foundation_calc_memo(info, results.foundation_results[0])

    docx_bytes = export_report_to_word_bytes(info, results, boq, frame_bundle=bundle)
    doc = Document(io.BytesIO(docx_bytes))
    full_text = "\n".join(p.text for p in doc.paragraphs)
    assert "1.2. Chọn sơ bộ kích thước kết cấu" in full_text
    assert "3.0. Mô hình, Kết quả & Bằng chứng Kiểm chứng Khung phẳng 2D" in full_text
    assert "Thuyết minh tính Dầm" in full_text
# --- BỔ SUNG KIỂM THỬ MẶT BẰNG & TƯỜNG XÂY RIÊNG TỪNG TẦNG ---

from ui.pages.p4_rebar_design import _autogenerate_slabs_from_grid
from utils.plotting import plot_story_plan


def test_per_story_floor_plan_and_wall_independence():
    """Kiểm chứng thay đổi ô trống, ban công và tường riêng trên 1 tầng hoạt động độc lập."""
    info = ProjectInfo()
    info.ensure_story_layouts(force_reset=True)

    # Tầng Trệt mặc định (ground) bỏ tường ngăn giữa, Lầu 1 (typical) có tường ngăn 100mm
    w_tr_b = next(w for w in info.stories[0].walls if w.segment_id == "X-B-0")
    w_l1_b = next(w for w in info.stories[1].walls if w.segment_id == "X-B-0")
    assert w_tr_b.thickness_mm == 100
    assert w_l1_b.thickness_mm == 100

    # Cho Lầu 1 vươn ban công trước 1.2m và Tầng Tum bỏ trống 2 ô sàn
    info.stories[1].front_cantilever_m = 1.2
    info.stories[-1].bay_modes["0-0"] = "Trống"
    info.stories[-1].bay_modes["0-3"] = "Trống"

    assert info.get_story_area_m2(info.stories[1]) > info.grid.footprint_area_m2
    assert info.get_story_area_m2(info.stories[-1]) < info.grid.footprint_area_m2

    # Tự sinh ô sàn phải bỏ qua 2 ô Trống của tầng Tum và tạo thêm ô BC-Truoc ở Lầu 1
    slabs = _autogenerate_slabs_from_grid(info)
    roof_lvl_name = get_story_slab_level_name(info.stories, len(info.stories) - 1)
    l1_lvl_name = get_story_slab_level_name(info.stories, 1)
    tum_slabs = [s for s in slabs if s.story_name == roof_lvl_name]
    l1_bcs = [s for s in slabs if s.story_name == l1_lvl_name and s.id == "BC-Truoc"]
    assert len(tum_slabs) == len(info.grid.y_spans_m) - 2
    assert len(l1_bcs) == 1 and l1_bcs[0].edge_condition == "cong_xon"

    # Kiểm chứng hàm vẽ mặt bằng riêng cho từng tầng nền trắng rõ nét
    for idx in range(info.num_stories):
        fig = plot_story_plan(info, story_index=idx)
        assert fig.layout.paper_bgcolor == "#FFFFFF"
# --- BỔ SUNG KIỂM THỬ LƯỚI TRỤC CHUNG & MẶT BẰNG DẦM - SÀN TỪNG TẦNG ---

from models.project_model import StoryBeam
from utils.plotting import plot_master_grid_plan, plot_story_framing_plan


def test_master_grid_and_story_framing_plan():
    """Kiểm chứng lưới trục dùng chung tách biệt mặt bằng Dầm-Sàn từng tầng và thêm dầm phụ."""
    info = ProjectInfo()
    info.ensure_story_layouts(force_reset=True)

    # 1. Lưới trục chuẩn dùng chung
    fig_master = plot_master_grid_plan(info)
    assert fig_master.layout.paper_bgcolor == "#FFFFFF"

    # 2. Chỉnh riêng Lầu 1: thêm 1 dầm phụ chia đôi ô (0, 1) và tăng chiều dày ô (0, 0) lên 140mm
    l1 = info.stories[1]
    base_beam_cnt = len(l1.beams)
    l1.bay_thickness_mm["0-0"] = 140
    l1.beams.append(
        StoryBeam(
            beam_id="DP-TEST-1",
            label="DP1",
            beam_type="Dầm phụ",
            x1_m=0.0,
            y1_m=6.2,
            x2_m=4.5,
            y2_m=6.2,
            b_mm=150,
            h_mm=300,
            active=True,
            is_secondary=True,
        )
    )

    # Tầng khác (Tầng Trệt) không bị ảnh hưởng bởi dầm phụ hay chiều dày ô sàn của Lầu 1
    assert len(info.stories[0].beams) == base_beam_cnt
    assert len(l1.beams) == base_beam_cnt + 1
    assert info.get_bay_thickness_mm(info.stories[0], 0, 0) == info.preliminary.slab_h_mm
    assert info.get_bay_thickness_mm(l1, 0, 0) == 140

    # Tự sinh ô sàn Bước 4 đọc đúng chiều dày 140mm của ô (0, 0) Lầu 1
    slabs = _autogenerate_slabs_from_grid(info)
    l1_lvl_name = get_story_slab_level_name(info.stories, 1)
    l1_s1 = next(s for s in slabs if s.story_name == l1_lvl_name and s.id == "S1")
    assert l1_s1.thickness_mm == 140

    # Kiểm chứng vẽ mặt bằng Dầm-Sàn (có và không phủ tường)
    fig_frame = plot_story_framing_plan(info, story_index=1, show_walls=True, show_beam_labels=True)
    assert fig_frame.layout.paper_bgcolor == "#FFFFFF"
    assert len(fig_frame.data) >= 5
# --- BỔ SUNG KIỂM THỬ BẰNG CHỨNG FEM AUDIT & THUYẾT MINH CHI TIẾT ---

from core.analysis.verification import (
    verify_beam_statics,
    verify_global_equilibrium_all_combos,
    verify_story_axial_equilibrium,
)


def test_fem_audit_verification_and_detailed_word_report():
    """Kiểm chứng 3 định lý cân bằng tĩnh học FEM đạt 100% và xuất sạch vào thuyết minh Word."""
    info = ProjectInfo(project_name="Nhà phố Audit FEM")
    info.ensure_story_layouts(force_reset=True)
    bundle = analyze_townhouse_frame(info, FrameBuildConfig(direction="X", axis_index=1))

    # 1. Cân bằng tổng thể 7 tổ hợp
    eq_checks = verify_global_equilibrium_all_combos(bundle)
    assert len(eq_checks) == len(bundle.combo_solutions) and len(eq_checks) >= 9
    assert all(c.ok for c in eq_checks)

    # 2. Đồng nhất thức giải tích từng nhịp dầm (M_mid - (Mi+Mj)/2 == wL^2/8)
    b_checks = verify_beam_statics(bundle, "ULS-1")
    assert len(b_checks) > 0
    assert all(b.ok for b in b_checks)

    # 3. Cân bằng lực dọc cắt ngang từng tầng
    st_checks = verify_story_axial_equilibrium(bundle, "ULS-1")
    assert len(st_checks) == info.num_stories + (1 if info.soil.foundation_neck_height_m > 1e-4 else 0)
    assert all(s.ok for s in st_checks)

    # 4. Thuyết minh Word chứa bảng kiểm chứng & không còn ký hiệu LaTeX thô
    results = ProjectResults()
    results.slab_results = [
        design_slab_panel(SlabPanel("S1", "Lầu 1", 4.0, 4.5, 120), "B25", "CB300-V").to_dict()
    ]
    results.beam_results = [
        design_beam("D1-T1", "Lầu 1", 4.5, 200, 400, 70.0, 50.0, 70.0, 90.0, "B25", "CB400-V", "CB240-T").to_dict()
    ]
    results.column_results = [
        design_column("C1-T1", "Tầng Trệt", 3.8, 200, 300, [(600.0, 35.0)], "B25", "CB400-V").to_dict()
    ]
    docx_bytes = export_report_to_word_bytes(info, results, frame_bundle=bundle)
    doc = Document(io.BytesIO(docx_bytes))
    full_text = "\n".join(p.text for p in doc.paragraphs)

    assert "Bảng 3.0a. Kiểm chứng cân bằng tĩnh học tổng thể" in full_text
    assert "Bảng 3.0b. Đối chiếu giải tích tĩnh học từng nhịp dầm" in full_text
    assert "Bảng 3.0c. Kiểm chứng cân bằng lực dọc cột" in full_text
    assert "\\frac" not in full_text
    assert "\\sqrt" not in full_text
from utils.calc_notes import (
    build_aux_calc_memo,
    build_load_calc_memo,
    build_preliminary_glossary_memo,
    build_stair_calc_memo,
)
from core.design.stair_design import design_two_flight_staircase
from core.loads.dead_live_load import get_default_finishing_layers
from core.loads.wind_load import calc_wind_loads_by_story


def test_all_memos_include_symbol_explanations():
    """Kiểm chứng mọi phần thuyết minh đều có mục Giải thích ký hiệu & ý nghĩa thông số."""
    info = ProjectInfo()
    info.ensure_story_layouts(force_reset=True)
    bundle = analyze_townhouse_frame(info, FrameBuildConfig())
    wind_rows = calc_wind_loads_by_story(info, direction="Y")

    slab_r = design_slab_panel(SlabPanel("S1", "Lầu 1", 4.0, 4.5, 120), "B25", "CB300-V").to_dict()
    beam_r = design_beam("D1-T1", "Lầu 1", 4.5, 200, 400, 70.0, 50.0, 70.0, 90.0, "B25", "CB400-V", "CB240-T").to_dict()
    col_r = design_column("C1-T1", "Tầng Trệt", 3.8, 200, 300, [(600.0, 35.0)], "B25", "CB400-V").to_dict()
    found_r = design_pile_cap("DC1", "1-A", 550.0, 660.0, 30.0, 200, 300, 250, 400.0, 1.5, "B25", "CB400-V").to_dict()
    stair_r = design_two_flight_staircase("THANG-1", "Lầu 1", 3.4, 21, 260, 1.1, 1.1, 2.4, 130, "B25", "CB300-V", "CB400-V", "CB240-T").to_dict()

    all_memos = [
        build_preliminary_glossary_memo(),
        build_load_calc_memo(info, get_default_finishing_layers(), wind_rows, "Y"),
        build_frame_calc_memo(info, bundle),
        build_slab_calc_memo(info, slab_r),
        build_beam_calc_memo(info, beam_r),
        build_column_calc_memo(info, col_r),
        build_foundation_calc_memo(info, found_r),
        build_stair_calc_memo(info, stair_r),
    ]
    for m in all_memos:
        assert "Giải thích ký hiệu" in m
    from utils.calc_notes import build_column_k_factor_memo
    k_memo = build_column_k_factor_memo(1.25)
    assert "TCVN 5574:2018" in k_memo
    assert "TCVN 9386" in k_memo
    assert "Nguyễn Đình Cống" in k_memo
# --- BỔ SUNG KIỂM THỬ THỐNG NHẤT KÝ HIỆU & THÔNG SỐ TỪ TAB 1 ĐẾN TAB 6 ---

from core.analysis.building_analysis import analyze_full_building


def test_unified_naming_and_full_building_sync_tab1_to_tab6():
    """Kiểm chứng đồng bộ 100% ký hiệu Dầm chính, Dầm dọc, Dầm phụ, Cột, Sàn từ Tab 1 đến Word."""
    info = ProjectInfo(project_name="Nhà phố Đồng bộ Tab 1-6")
    info.ensure_story_layouts(force_reset=True)

    # Thêm 1 dầm phụ DP1 vào Lầu 1 và đổi tiết diện 1 dầm dọc DD-1(A-B) lên 250x450 ở Tab 1
    l1 = info.stories[1]
    dd_target = next(b for b in l1.beams if b.beam_id == "BY-1-0")
    dd_target.b_mm, dd_target.h_mm = 250, 450
    l1.beams.append(
        StoryBeam(
            beam_id="DP-SYNC-1",
            label="DP1",
            beam_type="Dầm phụ",
            x1_m=0.0,
            y1_m=2.1,
            x2_m=4.5,
            y2_m=2.1,
            b_mm=150,
            h_mm=300,
            active=True,
            is_secondary=True,
        )
    )

    # Giải toàn công trình (Bước 3)
    full_res = analyze_full_building(info)
    beam_ids = {b.member_id for b in full_res.all_beam_envelopes}
    col_ids = {c.member_id for c in full_res.all_column_envelopes}

    # 1. Phải có đầy đủ Dầm chính (DC), Dầm dọc (DD) và Dầm phụ (DP) trùng khớp tên Tab 1
    assert "DC-A(1-2)-T2" in beam_ids
    assert "DD-1(A-B)-T2" in beam_ids
    assert "DP1-T2" in beam_ids

    # 2. Tiết diện chỉnh ở Tab 1 (250x450 cho DD-1(A-B) Lầu 1) phải truyền đúng sang Bước 3
    dd_env = next(b for b in full_res.all_beam_envelopes if b.member_id == "DD-1(A-B)-T2")
    assert (dd_env.b_mm, dd_env.h_mm) == (250, 450)

    # 3. Cột hợp nhất 2 phương dùng đúng ký hiệu trục 2D C1-A-T1, C2-E-T4...
    assert "C1-A-T1" in col_ids
    assert "C2-B-T2" in col_ids
    assert len(col_ids) == len(info.grid.x_labels) * len(info.grid.y_labels) * info.num_stories

    # 4. Sàn tự sinh khớp ký hiệu S1 (Lầu 1) và ST1 (Tầng Tum/Mái)
    slabs = _autogenerate_slabs_from_grid(info)
    l1_lvl_name = get_story_slab_level_name(info.stories, 1)
    roof_lvl_name = get_story_slab_level_name(info.stories, len(info.stories) - 1)
    assert any(s.story_name == l1_lvl_name and s.id in ("S1", "S1-1") for s in slabs)
    assert any(s.story_name == l1_lvl_name and s.id == "S1-2" for s in slabs)
    assert any(s.story_name == roof_lvl_name and s.id == "ST1" for s in slabs)

    # 5. Thiết kế toàn bộ dầm (DC + DD + DP) và xuất Word chứa đủ cả Dầm chính & Dầm dọc
    results = ProjectResults()
    for b_env in full_res.all_beam_envelopes:
        d = design_beam(
            b_env.member_id, b_env.story_name, b_env.span_m, b_env.b_mm, b_env.h_mm,
            b_env.M_left_neg_kNm, b_env.M_mid_pos_kNm, b_env.M_right_neg_kNm, b_env.V_max_kN,
            info.materials.concrete_grade, info.materials.main_rebar_grade, info.materials.stirrup_rebar_grade,
        ).to_dict()
        d["beam_type"] = b_env.beam_type
        results.beam_results.append(d)

    first_bundle = next(iter(full_res.frame_bundles.values()))
    docx_bytes = export_report_to_word_bytes(info, results, frame_bundle=first_bundle)
    doc = Document(io.BytesIO(docx_bytes))
    full_text = "\n".join(p.text for p in doc.paragraphs)
    assert "DC-" in full_text
    assert "DD-" in full_text
def test_detailed_preliminary_lists_all_elements_and_matches_ids():
    """Kiểm chứng Tab 6 liệt kê đầy đủ 100% Sàn, Ban công, Dầm (DC/DD/DP), Cột từng tầng và Móng theo đúng ký hiệu chuẩn."""
    from core.design.preliminary_sizing import calc_preliminary_sizing
    from models.project_model import ProjectInfo, StoryBeam

    info = ProjectInfo()
    info.ensure_story_layouts()

    # Bật 1 ban công mặt tiền ở Lầu 1 (T2), tắt 1 ô sàn mái và thêm 1 dầm phụ DP1 ở Tầng Trệt (T1)
    info.stories[1].front_cantilever_m = 1.2
    info.stories[-1].bay_modes["0-0"] = "Trống"
    info.stories[0].beams.append(
        StoryBeam(
            beam_id="DP-0-TEST",
            label="DP1",
            beam_type="Dầm phụ",
            x1_m=0.0,
            y1_m=2.1,
            x2_m=4.5,
            y2_m=2.1,
            b_mm=150,
            h_mm=300,
            active=True,
            is_secondary=True,
        )
    )

    rep = calc_preliminary_sizing(info, k_col_eccentricity=1.30)
    slabs = [e for e in rep.detailed_elements if e.category == "Sàn & Ban công"]
    beams = [e for e in rep.detailed_elements if e.category == "Dầm"]
    cols = [e for e in rep.detailed_elements if e.category == "Cột"]
    fnds = [e for e in rep.detailed_elements if e.category == "Móng"]

    # 1. Sàn & Ban công: tổng ô không trống + 1 ban công mặt tiền T2
    expected_non_empty_bays = sum(
        1
        for st_cfg in info.stories
        for mode in st_cfg.bay_modes.values()
        if mode != "Trống"
    )
    assert len(slabs) == expected_non_empty_bays + 1
    assert any(e.element_id == "BC-Truoc-T2" for e in slabs)

    # 2. Dầm: khớp 100% số đoạn dầm đang bật trên tất cả các tầng, bao gồm DP1-T1
    expected_active_beams = sum(1 for st_cfg in info.stories for b in st_cfg.beams if b.active)
    assert len(beams) == expected_active_beams
    assert any(e.element_id == "DP1-T1" and e.sub_type == "Dầm phụ" for e in beams)
    assert any(e.element_id == "DC-A(1-2)-T1" for e in beams)
    assert any(e.element_id == "DD-1(A-B)-T1" for e in beams)

    # 3. Cột: đủ số nút trục × số tầng, đúng ký hiệu C{X}-{Y}-T{k}
    n_nodes = len(info.grid.x_labels) * len(info.grid.y_labels)
    assert len(cols) == n_nodes * len(info.stories)
    assert any(e.element_id == "C1-A-T1" for e in cols)
    assert any(e.element_id == f"C1-A-T{len(info.stories)}" for e in cols)

    # 4. Móng: kiểm tra cả 3 giải pháp Móng cọc ép (DC-), Móng đơn (M-), Móng băng (MB-Trục )
    assert len(fnds) == n_nodes
    assert all(e.element_id.startswith("DC-") for e in fnds)

    info.soil.foundation_type = "Móng đơn"
    rep_don = calc_preliminary_sizing(info)
    fnds_don = [e for e in rep_don.detailed_elements if e.category == "Móng"]
    assert len(fnds_don) == n_nodes
    assert all(e.element_id.startswith("M-") for e in fnds_don)

    info.soil.foundation_type = "Móng băng"
    rep_bang = calc_preliminary_sizing(info)
    fnds_bang = [e for e in rep_bang.detailed_elements if e.category == "Móng"]
    assert len(fnds_bang) == len(info.grid.x_labels)
    assert all(e.element_id.startswith("MB-Trục ") for e in fnds_bang)


def test_apply_detailed_preliminary_syncs_and_roundtrips_json():
    """Kiểm chứng áp dụng kích thước riêng từng cấu kiện đồng bộ 1-1 vào ProjectInfo và bảo toàn khi to_dict/from_dict."""
    from core.design.preliminary_sizing import (
        apply_detailed_preliminary_to_project,
        calc_preliminary_sizing,
    )
    from models.project_model import ProjectInfo

    info = ProjectInfo()
    info.stories[1].front_cantilever_m = 1.2
    info.ensure_story_layouts()
    rep = calc_preliminary_sizing(info)

    selections = {e.uid: (e.rec_b_mm, e.rec_h_mm) for e in rep.detailed_elements}
    # Tùy chỉnh riêng từng loại cấu kiện
    selections["SLAB:0:0-0"] = (0, 140)
    selections["SLAB:1:BC-FRONT"] = (0, 130)
    selections["BEAM:0:BX-A-0"] = (250, 450)
    selections["COL:0:1-A"] = (250, 350)
    selections["COL:3:1-A"] = (200, 250)
    selections["FND:DC-1-A"] = (4, 850)

    updated_cfg = apply_detailed_preliminary_to_project(info, selections, rep)

    assert info.get_bay_thickness_mm(info.stories[0], 0, 0) == 140
    assert info.stories[1].front_cantilever_h_mm == 130
    bm_a = info.find_grid_beam(info.stories[0], "X", "A", 0)
    assert bm_a is not None and bm_a.b_mm == 250 and bm_a.h_mm == 450
    assert info.get_column_section_mm(info.stories[0], "1-A") == (250, 350)
    assert info.get_column_section_mm(info.stories[3], "1-A") == (200, 250)
    assert info.foundation_prelim_dims["DC-1-A"] == [4, 850]
    assert updated_cfg.main_beam_b_mm == 250 and updated_cfg.main_beam_h_mm == 450
    assert updated_cfg.col_b_mm == 250 and updated_cfg.col_h_mm == 350

    # Kiểm chứng lưu / nạp lại JSON không mất dữ liệu mới
    restored = ProjectInfo.from_dict(info.to_dict())
    assert restored.get_column_section_mm(restored.stories[0], "1-A") == (250, 350)
    assert restored.get_column_section_mm(restored.stories[3], "1-A") == (200, 250)
    assert restored.stories[1].front_cantilever_h_mm == 130
    assert restored.foundation_prelim_dims["DC-1-A"] == [4, 850]


def test_evaluate_size_status_badges():
    """Kiểm chứng hàm đối chiếu trạng thái kích thước chọn so với đề xuất TCVN."""
    from ui.ui_helpers import evaluate_size_status

    assert evaluate_size_status(0, 100, 0, 120, mode="slab").startswith("⚠️")
    assert evaluate_size_status(0, 120, 0, 120, mode="slab").startswith("✅")
    assert evaluate_size_status(0, 160, 0, 120, mode="slab").startswith("ℹ️")

    assert evaluate_size_status(200, 350, 200, 400, mode="section").startswith("⚠️")
    assert evaluate_size_status(200, 400, 200, 400, mode="section").startswith("✅")
    assert evaluate_size_status(300, 500, 200, 400, mode="section").startswith("ℹ️")

    assert evaluate_size_status(2, 700, 3, 700, mode="pile").startswith("⚠️")
    assert evaluate_size_status(3, 700, 3, 700, mode="pile").startswith("✅")
    assert evaluate_size_status(5, 800, 3, 700, mode="pile").startswith("ℹ️")
def test_prelim_apply_sync_state_red_green_transitions():
    """Kiểm chứng vòng đời Đỏ -> Xanh -> Sửa lại (Đỏ) -> Xác nhận lại (Xanh) của nút Áp dụng Tab 6."""
    from core.design.preliminary_sizing import (
        apply_detailed_preliminary_to_project,
        calc_preliminary_sizing,
    )
    from models.project_model import ProjectInfo
    from ui.ui_helpers import compute_prelim_sync_state

    info = ProjectInfo()
    info.ensure_story_layouts()
    rep = calc_preliminary_sizing(info)
    draft = {el.uid: (el.rec_b_mm, el.rec_h_mm) for el in rep.detailed_elements}

    # 1. Chưa nhấn Áp dụng -> Màu Đỏ
    is_synced, n_pending = compute_prelim_sync_state(rep.detailed_elements, draft, None)
    assert is_synced is False
    assert n_pending == len(rep.detailed_elements)

    # 2. Nhấn Áp dụng -> Áp vào ProjectInfo & lưu snapshot -> Màu Xanh
    apply_detailed_preliminary_to_project(info, draft, rep)
    snapshot = dict(draft)
    rep_after = calc_preliminary_sizing(info)
    is_synced, n_pending = compute_prelim_sync_state(rep_after.detailed_elements, draft, snapshot)
    assert is_synced is True
    assert n_pending == 0

    # 3. Đã nhấn nhưng người dùng sửa lại 1 cấu kiện dầm -> Tự động chuyển lại Màu Đỏ
    draft["BEAM:0:BX-A-0"] = (250, 450)
    is_synced, n_pending = compute_prelim_sync_state(rep_after.detailed_elements, draft, snapshot)
    assert is_synced is False
    assert n_pending == 1

    # 4. Người dùng xác nhận nhấn Áp dụng lại -> Chuyển lại Màu Xanh
    apply_detailed_preliminary_to_project(info, draft, rep_after)
    snapshot = dict(draft)
    rep_final = calc_preliminary_sizing(info)
    is_synced, n_pending = compute_prelim_sync_state(rep_final.detailed_elements, draft, snapshot)
    assert is_synced is True
    assert n_pending == 0
def test_brand_author_logo_and_theme_css():
    """Kiểm chứng thông tin tác giả, cơ chế nạp logo (file thật hoặc SVG dự phòng), 8 chế độ màu & màu nhấn tùy chọn."""
    from ui.ui_helpers import (
        AUTHOR_COMPANY_LINE,
        AUTHOR_NAME,
        THEME_PRESETS,
        build_theme_css,
        get_logo_data_uri,
    )

    assert "Nguyễn Quang Minh" in AUTHOR_NAME
    assert "Nguyễn Gia" in AUTHOR_COMPANY_LINE

    uri, _ = get_logo_data_uri()
    assert uri.startswith("data:image/")

    expected_themes = (
        "dark",
        "cad_midnight",
        "nguyengia_dark",
        "obsidian_amber",
        "light",
        "nguyengia",
        "warm_paper",
        "architect_teal",
    )
    assert len(THEME_PRESETS) >= 8
    for key in expected_themes:
        assert key in THEME_PRESETS
        assert THEME_PRESETS[key]["mode"] in ("dark", "light")
        css = build_theme_css(theme_key=key, font_size="15px", compact=True)
        assert "<style>" in css and "</style>" in css
        assert THEME_PRESETS[key]["app_bg"] in css

    # Kiểm chứng ghi đè màu nhấn tùy chọn (Color Picker)
    css_custom = build_theme_css(theme_key="nguyengia", custom_accent="#e11d48")
    assert "#e11d48" in css_custom
    # Chống hồi quy lỗi chữ nhãn pill bị chìm màu trên nền tối
    css_dark = build_theme_css(theme_key="dark")
    assert ".nhapho-zone-mixed span{" not in css_dark
    assert ".nhapho-zone-hdr span.nhapho-pill.nhapho-pill-check" in css_dark
    assert "color:#14532d !important;" in css_dark
def test_plan_dark_bg_and_glow_highlights():
    """Kiểm chứng chuyển đổi nền bản vẽ Trắng/Đen CAD và hiệu ứng phát sáng Dầm, Ô sàn, Ban công, Tường."""
    from models.project_model import ProjectInfo
    from utils.plotting import plot_master_grid_plan, plot_story_framing_plan

    info = ProjectInfo()
    info.stories[0].front_cantilever_m = 1.2
    info.ensure_story_layouts()

    # 1. Nền Trắng & Nền Đen cho Hệ lưới trục chuẩn
    fig_grid_light = plot_master_grid_plan(info, dark_bg=False)
    fig_grid_dark = plot_master_grid_plan(info, dark_bg=True)
    assert fig_grid_light.layout.paper_bgcolor == "#FFFFFF"
    assert fig_grid_dark.layout.paper_bgcolor == "#0B1120"
    assert fig_grid_dark.layout.plot_bgcolor == "#0F172A"

    # 2. Nền Đen CAD + phát sáng đồng thời Dầm, Ô sàn, Ban công và Tường
    fig_hl = plot_story_framing_plan(
        info,
        story_index=0,
        show_walls=False,  # Kiểm chứng tường đang chọn vẫn phát sáng ngay cả khi tắt lớp tường
        dark_bg=True,
        highlight_beam_ids=["BX-A-0"],
        highlight_bay_keys=["0-0"],
        highlight_wall_ids=["X-A-0"],
        highlight_cantilevers=["front"],
    )
    assert fig_hl.layout.paper_bgcolor == "#0B1120"
    trace_names = {tr.name for tr in fig_hl.data if getattr(tr, "name", None)}
    assert "✨ Dầm đang chọn" in trace_names
    assert "✨ Ô sàn đang chọn" in trace_names
    assert "✨ Tường đang chọn" in trace_names

    ann_texts = [ann.text for ann in fig_hl.layout.annotations]
    assert any("★ DC-A(1-2)" in t for t in ann_texts)
    assert any("★ <b>S1</b>" in t for t in ann_texts)
    assert any("★ BC trước" in t for t in ann_texts)
    assert any("★ Tường 200mm" in t for t in ann_texts)
def test_smooth_render_uirevision_antiflicker_and_prelim_cache_key():
    """Kiểm chứng tối ưu mượt: xóa sạch CSS :has(), gộp trace Plotly và khóa cache sơ bộ."""
    from core.loads.dead_live_load import get_default_finishing_layers
    from models.project_model import ProjectInfo
    from ui.pages.p1_project_setup import _compute_prelim_cache_key
    from ui.ui_helpers import build_theme_css
    from utils.plotting import plot_master_grid_plan, plot_story_framing_plan

    info = ProjectInfo()
    info.ensure_story_layouts()

    # 1. Plotly giữ nguyên uirevision, tắt transition và gộp trace gọn nhẹ (<= 10 trace thay vì ~50)
    fig_g = plot_master_grid_plan(info, dark_bg=True)
    fig_f_plain = plot_story_framing_plan(info, story_index=0, show_walls=True, dark_bg=True)
    fig_f_hl = plot_story_framing_plan(info, story_index=0, dark_bg=True, highlight_beam_ids=["BX-A-0"])
    assert fig_g.layout.uirevision == "master-grid-1"
    assert len(fig_g.data) == 2
    assert len(fig_f_plain.data) <= 10
    assert fig_f_hl.layout.uirevision == "framing-s0-1"
    assert fig_f_hl.layout.transition.duration == 0

    # 2. CSS chống chớp mờ và KHÔNG chứa bộ chọn nặng :has(
    css = build_theme_css(theme_key="dark")
    assert "[data-stale='true']{opacity:1 !important;" in css
    assert ":has(" not in css

    # 3. Khóa cache sơ bộ ổn định khi không đổi và đổi ngay khi sửa mô hình / hệ số k
    layers = get_default_finishing_layers()
    k1 = _compute_prelim_cache_key(info, 1.25, layers)
    k2 = _compute_prelim_cache_key(info, 1.25, layers)
    k3 = _compute_prelim_cache_key(info, 1.35, layers)
    assert k1 == k2
    assert k1 != k3

    info.stories[0].beams[0].h_mm = 500
    k4 = _compute_prelim_cache_key(info, 1.25, layers)
    assert k4 != k1
def test_full_load_transfer_conservation_charts_memo_and_word():
    """Kiểm chứng bảo toàn 100% tải trọng 4 cấp (Sàn->Dầm->Cột->Móng), biểu đồ Sankey/2D, thuyết minh & xuất Word."""
    import io
    from docx import Document

    from core.analysis.load_transfer import build_full_load_transfer_report
    from core.loads.dead_live_load import get_default_finishing_layers
    from exporters.word_report_exporter import export_report_to_word_bytes
    from models.project_model import ProjectInfo, StoryBeam
    from models.result_model import ProjectResults
    from utils.calc_notes import build_load_transfer_memo
    from utils.plotting import plot_load_transfer_plan, plot_load_transfer_sankey

    info = ProjectInfo()
    info.stories[1].front_cantilever_m = 1.2
    info.stories[-1].bay_modes["0-0"] = "Trống"
    info.ensure_story_layouts()
    info.stories[0].beams.append(
        StoryBeam(
            beam_id="DP-LT-TEST",
            label="DP1",
            beam_type="Dầm phụ",
            x1_m=0.0,
            y1_m=2.1,
            x2_m=4.5,
            y2_m=2.1,
            b_mm=150,
            h_mm=300,
            active=True,
            is_secondary=True,
        )
    )

    layers = get_default_finishing_layers()
    rep = build_full_load_transfer_report(info, finishing_layers=layers)

    # 1. Kiểm chứng bảo toàn tải trọng tuyệt đối qua cả 4 cấp (Tiêu chuẩn & Tính toán)
    assert rep.balance_ok is True
    assert rep.balance_err_std_kN <= 0.05
    assert rep.balance_err_des_kN <= 0.05
    assert abs(rep.total_source_des_kN - rep.total_at_beams_plus_col_des_kN) <= 0.2
    assert abs(rep.total_source_des_kN - rep.total_at_t1_cols_des_kN) <= 0.2
    assert abs(rep.total_source_des_kN - rep.total_at_foundations_des_kN) <= 0.05
    assert any(s.panel_id == "BC-Truoc-T2" for s in rep.slab_items)
    assert any(b.full_id == "DP1-T1" for b in rep.beam_items)

    # 2. Kiểm chứng cộng dồn lực dọc cột tăng đơn điệu từ tầng mái xuống tầng trệt
    col_1a = sorted(
        [c for c in rep.column_story_items if c.axis_id == "1-A"],
        key=lambda x: x.story_index,
    )
    assert len(col_1a) == info.num_stories
    for idx in range(len(col_1a) - 1):
        assert col_1a[idx].cum_des_kN > col_1a[idx + 1].cum_des_kN

    # 3. Kiểm chứng 2 biểu đồ Sankey & Mặt bằng 2D (cả 2 chế độ & nền Đen CAD)
    fig_sankey = plot_load_transfer_sankey(rep, load_state="design", dark_bg=True)
    fig_p1 = plot_load_transfer_plan(info, rep, story_index=0, view_mode="slab_to_beam", dark_bg=True)
    fig_p2 = plot_load_transfer_plan(info, rep, story_index=0, view_mode="tributary_to_col", dark_bg=False)
    assert fig_sankey.layout.paper_bgcolor == "#0B1120"
    assert len(fig_sankey.data) == 1
    assert fig_p1.layout.paper_bgcolor == "#0B1120"
    assert fig_p2.layout.paper_bgcolor == "#FFFFFF"

    # 4. Kiểm chứng thuyết minh chi tiết & đồng bộ xuất Word (không sót lệnh LaTeX thô)
    memo = build_load_transfer_memo(info, rep)
    assert "BẢO TOÀN 100%" in memo
    assert "Giải thích ký hiệu" in memo

    docx_bytes = export_report_to_word_bytes(info, ProjectResults())
    doc = Document(io.BytesIO(docx_bytes))
    full_text = "\n".join(p.text for p in doc.paragraphs)
    assert "2.2. Sơ đồ truyền tải trọng 4 cấp" in full_text
    assert "\\frac" not in full_text
    assert "\\text" not in full_text
def test_app_lazy_step_loader_and_cache_clearing():
    """Kiểm chứng cơ chế nạp lười theo trang của app.py và dọn sạch cache khi đổi dự án."""
    from app import STEP_MODULE_MAP, clear_derived_caches, load_step_module
    from ui.components.sidebar import STEPS

    assert len(STEP_MODULE_MAP) == len(STEPS)
    for step_lbl in STEPS:
        mod = load_step_module(step_lbl)
        assert callable(getattr(mod, "render", None))

    dummy_state = {
        "_prelim_cache_key": "abc",
        "_prelim_cache_report": object(),
        "_lt_cache_key": "def",
        "_lt_cache_report": object(),
        "building_analysis": object(),
        "frame_bundle": object(),
        "keep_other_key": 123,
    }
    clear_derived_caches(dummy_state)
    assert "_prelim_cache_key" not in dummy_state
    assert "building_analysis" not in dummy_state
    assert dummy_state["keep_other_key"] == 123


def test_stepped_column_sections_sync_tab1_to_fem_and_rebar():
    """Kiểm chứng đồng bộ tiết diện cột giật cấp theo từng tầng từ Tab 1 -> FEM 2D (Bước 3) -> Thiết kế thép cột (Bước 4)."""
    from core.analysis.beam_analysis import FrameBuildConfig, analyze_townhouse_frame
    from core.analysis.building_analysis import analyze_full_building
    from core.analysis.verification import (
        verify_beam_statics,
        verify_global_equilibrium_all_combos,
        verify_story_axial_equilibrium,
    )
    from core.design.column_design import design_column
    from models.project_model import ProjectInfo

    info = ProjectInfo(project_name="Nhà phố Cột giật cấp")
    info.ensure_story_layouts(force_reset=True)

    # Thiết lập cột trục 1-A giật cấp qua 4 tầng: T1=300x400, T2=250x350, T3=200x300, T4=200x250
    stepped_sizes = [(300, 400), (250, 350), (200, 300), (200, 250)]
    for s_idx, (cb, ch) in enumerate(stepped_sizes):
        info.set_column_section_mm(info.stories[s_idx], "1-A", cb, ch)

    # 1. Kiểm chứng FEM 2D khung trục A (phương X) nhận đúng tiết diện cột từng tầng và đạt 3 định lý Audit
    bundle_a = analyze_townhouse_frame(
        info,
        FrameBuildConfig(direction="X", axis_index=0, use_story_sections=True),
    )
    col_members_1a = {
        m.id: (m.b_mm, m.h_mm)
        for m in bundle_a.members
        if m.member_type == "column" and m.id.startswith("C1-A-")
    }
    assert col_members_1a["C1-A-T1"] == (300, 400)
    assert col_members_1a["C1-A-T2"] == (250, 350)
    assert col_members_1a["C1-A-T3"] == (200, 300)
    assert col_members_1a["C1-A-T4"] == (200, 250)

    assert all(c.ok for c in verify_global_equilibrium_all_combos(bundle_a))
    assert all(b.ok for b in verify_beam_statics(bundle_a, "ULS-1"))
    assert all(s.ok for s in verify_story_axial_equilibrium(bundle_a, "ULS-1"))

    # 2. Kiểm chứng Giải toàn công trình (Bước 3) & Thiết kế thép cột (Bước 4) đồng bộ đúng tiết diện từng tầng
    full_res = analyze_full_building(info)
    assert full_res.summary_counts["n_unique_col_sections"] >= 4

    c_env_map = {c.member_id: c for c in full_res.all_column_envelopes}
    assert (c_env_map["C1-A-T1"].b_mm, c_env_map["C1-A-T1"].h_mm) == (300, 400)
    assert (c_env_map["C1-A-T4"].b_mm, c_env_map["C1-A-T4"].h_mm) == (200, 250)

    res_t1 = design_column(
        col_id=c_env_map["C1-A-T1"].member_id,
        story_name=c_env_map["C1-A-T1"].story_name,
        height_m=c_env_map["C1-A-T1"].height_m,
        b_mm=c_env_map["C1-A-T1"].b_mm,
        h_mm=c_env_map["C1-A-T1"].h_mm,
        pairs_N_M=[(c_env_map["C1-A-T1"].N_max_kN, c_env_map["C1-A-T1"].M_corr_Nmax_kNm)],
        concrete_grade=info.materials.concrete_grade,
        main_rebar_grade=info.materials.main_rebar_grade,
    ).to_dict()
    assert (res_t1["b_mm"], res_t1["h_mm"]) == (300, 400)
# =============================================================================
# BỘ KIỂM THỬ AUDIT ĐỒNG BỘ TOÀN HỆ THỐNG (TAB 1 -> TAB 2 -> TAB 3 -> TAB 4 -> TAB 5 -> TAB 6)
# =============================================================================

def test_sync_load_transfer_vs_fem_with_cantilever_dp_and_gamma_n():
    """Khóa đồng bộ Tab 2 <-> Tab 3 (FEM): có ban công, dầm phụ DP, cột giật cấp và hệ số γ_n."""
    import copy

    from config.load_standards import IMPORTANCE_FACTORS
    from core.analysis.building_analysis import analyze_full_building
    from core.analysis.load_transfer import build_full_load_transfer_report
    from models.project_model import ProjectInfo

    info = ProjectInfo()
    info.ensure_story_layouts()
    # Chọn cấp công trình có hệ số γ_n != 1.0 (nếu tồn tại trong bảng chuẩn)
    for k_cls, g_val in IMPORTANCE_FACTORS.items():
        if abs(g_val - 1.0) > 1e-6:
            info.importance_class = k_cls
            break

    # Thêm ban công mặt tiền ở Lầu 1 & giật cấp cột T2
    if len(info.stories) >= 2:
        info.stories[1].front_cantilever_m = 1.2
        info.stories[1].front_cantilever_h_mm = 130
        info.set_column_section_mm(info.stories[1], "1-A", 200, 250)

    # Thêm 1 dầm phụ DP1 chia đôi ô sàn (0,0) ở Tầng Trệt
    st0 = info.stories[0]
    dp = copy.deepcopy(st0.beams[0])
    dp.beam_id = "DP1-SYNC"
    dp.label = "DP1"
    dp.beam_type = "Dầm phụ"
    dp.is_secondary = True
    dp.active = True
    dp.b_mm = 150
    dp.h_mm = 300
    dp.x1_m = info.grid.x_coords_m[0]
    dp.x2_m = info.grid.x_coords_m[1]
    dp.y1_m = 0.5 * (info.grid.y_coords_m[0] + info.grid.y_coords_m[1])
    dp.y2_m = dp.y1_m
    st0.beams.append(dp)

    lt = build_full_load_transfer_report(info)
    full = analyze_full_building(info, include_wind=True, use_wall_layout=True)

    assert lt.balance_ok is True
    assert abs(lt.gamma_n - IMPORTANCE_FACTORS[info.importance_class]) < 1e-6
    dp_lt = next(b for b in lt.beam_items if b.beam_id == "DP1-SYNC")
    assert dp_lt.trib_slab_area_m2 > 0.0
    assert dp_lt.total_des_kN > dp_lt.g_self_des_kN_m * dp_lt.length_m
    assert full.lt_vs_fem_diff_pct <= 1.0
    assert any(c.Mx_max_kNm > 0.0 and c.My_max_kNm > 0.0 for c in full.all_column_envelopes)
    assert all(r.N_std_kN > 0.0 for r in full.all_support_envelopes)


def test_sync_column_axis_swap_in_y_frame_and_inactive_beam():
    """Kiểm chứng đảo trục b<->h của cột khi giải khung Y và loại bỏ hoàn toàn dầm active=False."""
    from core.analysis.beam_analysis import FrameBuildConfig, analyze_townhouse_frame
    from core.analysis.building_analysis import analyze_full_building
    from core.analysis.load_transfer import build_full_load_transfer_report
    from models.project_model import ProjectInfo

    info = ProjectInfo()
    info.grid.x_spans_m = [4.0, 4.0]
    info.grid.y_spans_m = [4.0, 4.0]
    info.stories = info.stories[:2]
    for st in info.stories:
        st.beams = []
        st.walls = []
        st.column_sections = {}
    info.ensure_story_layouts()

    for st in info.stories:
        for xl in info.grid.x_labels:
            for yl in info.grid.y_labels:
                info.set_column_section_mm(st, f"{xl}-{yl}", 200, 400)

    # Tắt 1 dầm trục giữa ở tầng Trệt
    target_bm = next(b for b in info.stories[0].beams if b.beam_id == "BX-B-0")
    target_bm.active = False

    bx = analyze_townhouse_frame(info, FrameBuildConfig(direction="X", axis_index=1))
    by = analyze_townhouse_frame(info, FrameBuildConfig(direction="Y", axis_index=1))

    col_x = next(m for m in bx.members if m.member_type == "column")
    col_y = next(m for m in by.members if m.member_type == "column")
    assert (col_x.b_mm, col_x.h_mm) == (200, 400)
    assert (col_y.b_mm, col_y.h_mm) == (400, 200)
    # Envelope vẫn giữ tiết diện chuẩn Tab 1 (200x400)
    assert all((c.b_mm, c.h_mm) == (200, 400) for c in by.column_envelopes)

    lt = build_full_load_transfer_report(info)
    full = analyze_full_building(info)
    assert lt.balance_ok is True
    assert all(b.beam_id != "BX-B-0" for b in lt.beam_items if b.story_index == 0)
    assert all(b.member_id != "DC-B(1-2)-T1" for b in full.all_beam_envelopes)


def test_sync_preliminary_sizing_matches_load_transfer_4_levels():
    """Khóa đồng bộ lực dọc cột giữa Tab 1.6 (Sơ bộ tiết diện) và Tab 2 (Truyền tải 4 cấp)."""
    from core.analysis.load_transfer import build_full_load_transfer_report
    from core.design.preliminary_sizing import calc_preliminary_sizing
    from models.project_model import ProjectInfo

    info = ProjectInfo()
    info.ensure_story_layouts()
    lt = build_full_load_transfer_report(info)
    prelim = calc_preliminary_sizing(info)

    t1_max_lt = max(c.cum_des_kN for c in lt.column_story_items if c.story_index == 0)
    assert abs(prelim.max_col_N_design_kN - t1_max_lt) <= 0.2

    lt_col_map = {(c.story_index, c.axis_id): c.cum_des_kN for c in lt.column_story_items}
    col_detailed = [e for e in prelim.detailed_elements if e.category == "Cột"]
    assert len(col_detailed) == len(lt.column_story_items)
    for el in col_detailed:
        ax = el.ref_key.split(":", 1)[1]
        expected_n = round(lt_col_map[(el.story_index, ax)], 1)
        assert f"N_tt = {expected_n:.1f} kN" in el.auto_input_summary


def test_sync_word_report_no_duplicate_memos_and_two_way_wind():
    """Khóa đồng bộ Word Bước 6: không lặp 5 lần thuyết minh Chương 1.2, đủ gió 2 phương X-Y & tổng hợp toàn nhà."""
    import io

    from docx import Document

    from core.analysis.building_analysis import analyze_full_building
    from exporters.word_report_exporter import _clean_memo_to_plain_lines, export_report_to_word_bytes
    from models.project_model import ProjectInfo
    from models.result_model import ProjectResults
    from utils.calc_notes import build_column_k_factor_memo

    info = ProjectInfo()
    info.ensure_story_layouts()
    full_res = analyze_full_building(info)
    first_bundle = next(iter(full_res.frame_bundles.values()))

    docx_bytes = export_report_to_word_bytes(
        info,
        ProjectResults(),
        boq_report=None,
        frame_bundle=first_bundle,
        building_analysis=full_res,
    )
    doc = Document(io.BytesIO(docx_bytes))
    full_text = "\n".join(p.text for p in doc.paragraphs)

    assert "Bảng 2.1a" in full_text
    assert "Bảng 2.1b" in full_text
    assert "3.0a. Tổng hợp Phân tích Toàn công trình" in full_text
    assert "3.0. Mô hình, Kết quả & Bằng chứng Kiểm chứng Khung phẳng 2D" in full_text

    k_first_line = _clean_memo_to_plain_lines(build_column_k_factor_memo(1.25))[0]
    assert full_text.count(k_first_line) == 1


def test_sync_app_clear_derived_caches_clears_boq_and_p4_sigs():
    """Kiểm chứng clear_derived_caches trong app.py dọn sạch boq_report và chữ ký đồng bộ Bước 4-5."""
    from app import clear_derived_caches

    state = {
        "project_info": "KEEP",
        "boq_report": "OLD_BOQ",
        "boq_sync_sig": "OLD_SIG",
        "p4_slab_sync_sig": "OLD_S",
        "p4_beam_sync_sig": "OLD_B",
        "p4_col_sync_sig": "OLD_C",
        "p4_fnd_sync_sig": "OLD_F",
        "building_analysis": "OLD_FEM",
    }
    clear_derived_caches(state)
    assert state == {"project_info": "KEEP"}


def test_sync_boq_detailed_columns_dp_empty_bay_and_strip_footing():
    """Khóa đồng bộ BOQ: cột giật cấp, dầm phụ DP, ô Trống, đà kiềng Móng băng, bậc thang & thép Lanh tô."""
    import copy

    from core.boq import BOQSettings, get_story_columns_detailed, get_tie_beam_lengths
    from core.boq.boq_aggregator import aggregate_project_boq
    from core.design.aux_elements import design_lintel
    from core.design.stair_design import design_two_flight_staircase
    from models.project_model import ProjectInfo
    from models.result_model import ProjectResults

    # 1. Cột giật cấp + Dầm phụ DP + Ô Trống phản ánh trực tiếp vào BOQ
    info_base = ProjectInfo()
    info_base.ensure_story_layouts()
    res_empty = ProjectResults()
    rep_base = aggregate_project_boq(info_base, res_empty, BOQSettings())

    info_mod = ProjectInfo()
    info_mod.ensure_story_layouts()
    info_mod.set_column_section_mm(info_mod.stories[0], "1-A", 300, 450)
    dp = copy.deepcopy(info_mod.stories[0].beams[0])
    dp.beam_id = "DP-BOQ-1"
    dp.label = "DP1"
    dp.beam_type = "Dầm phụ"
    dp.is_secondary = True
    dp.active = True
    dp.b_mm = 200
    dp.h_mm = 350
    info_mod.stories[0].beams.append(dp)
    rep_mod = aggregate_project_boq(info_mod, res_empty, BOQSettings())

    assert rep_mod.kpi["total_concrete_net_m3"] > rep_base.kpi["total_concrete_net_m3"]
    assert rep_mod.kpi["total_rebar_net_kg"] > rep_base.kpi["total_rebar_net_kg"]

    # Tắt 1 ô sàn thành "Trống" -> bê tông sàn phải giảm
    info_void = ProjectInfo()
    info_void.ensure_story_layouts()
    info_void.stories[0].bay_modes["0-0"] = "Trống"
    rep_void = aggregate_project_boq(info_void, res_empty, BOQSettings())
    assert rep_void.kpi["total_concrete_net_m3"] < rep_base.kpi["total_concrete_net_m3"]

    # 2. Móng băng không tính trùng đà kiềng phương Y
    info_iso = ProjectInfo()
    info_iso.soil.foundation_type = "Móng đơn"
    info_iso.ensure_story_layouts()
    t1_iso = get_story_columns_detailed(info_iso, info_iso.stories[0], 0, res_empty, BOQSettings())
    tie_iso = get_tie_beam_lengths(info_iso, t1_iso)

    info_strip = ProjectInfo()
    info_strip.soil.foundation_type = "Móng băng"
    info_strip.ensure_story_layouts()
    t1_strip = get_story_columns_detailed(info_strip, info_strip.stories[0], 0, res_empty, BOQSettings())
    tie_strip = get_tie_beam_lengths(info_strip, t1_strip)
    assert tie_iso["include_y"] is True
    assert tie_strip["include_y"] is False
    assert tie_strip["center_len_m"] < tie_iso["center_len_m"]

    # 3. Cầu thang (gồm bậc + DCN) & Lanh tô (gồm ván khuôn + đọc đúng thép Bước 4)
    res_aux = ProjectResults()
    st_res = design_two_flight_staircase(
        "THANG-1", "Điển hình", 3.4, 21, 260.0, 1.1, 1.1, 2.4, 130,
        "B25", "CB240-T", "CB300-V", "CB240-T", landing_beam_h_mm=350,
    ).to_dict()
    st_res["landing_beam_h_mm"] = 350
    st_res["well_width_m"] = 2.4
    res_aux.stair_results = [st_res]

    lin_res = design_lintel("LT-1.4m", 1.4, 200, 1.2, 200, "B25", "CB300-V", "CB240-T").to_dict()
    lin_res["kind"] = "lintel"
    res_aux.aux_results = [lin_res]

    rep_aux = aggregate_project_boq(info_base, res_aux, BOQSettings())
    assert any("Bậc" in it.element_name for it in rep_aux.concrete_items)
    assert any("Lanh tô" in it.element_name for it in rep_aux.formwork_items)
    assert any("DCN" in it.element_name for it in rep_aux.formwork_items)
    assert any("DCN 200×350" in it.element_name for it in rep_aux.rebar_items)
# =============================================================================
# BỘ KIỂM THỬ KIỂM CHỨNG FEM 6 LỚP (BENCHMARK GIẢI TÍCH + CÂN BẰNG NÚT/CẮT TẦNG + THUYẾT MINH)
# =============================================================================

def test_fem_solver_benchmarks_all_5_classical_cases_pass():
    """Lớp 1: Chứng minh solve_frame_2d khớp nghiệm đóng trên cả 5 bài toán chuẩn (B1, B2, B3, B4a, B4b)."""
    from core.analysis.verification import run_solver_benchmarks

    checks = run_solver_benchmarks()
    codes = {c.code for c in checks}
    assert {"B1", "B2", "B3", "B4a", "B4b"}.issubset(codes)
    assert len(checks) >= 14
    assert all(c.ok for c in checks)
    # Các bài toán thuần dầm/công-xôn/Clapeyron phải chính xác gần như tuyệt đối (< 0.05%)
    for c in checks:
        if c.code in {"B1", "B2", "B3"}:
            assert c.rel_err_pct <= 0.05


def test_fem_joint_equilibrium_all_free_nodes_zero_residual():
    """Lớp 3: Kiểm chứng cân bằng lực & mô men tại toàn bộ nút khung tự do trên mô hình có ban công."""
    from core.analysis.building_analysis import analyze_full_building
    from core.analysis.verification import verify_joint_equilibrium
    from models.project_model import ProjectInfo

    info = ProjectInfo()
    info.ensure_story_layouts()
    if len(info.stories) >= 2:
        info.stories[1].front_cantilever_m = 1.2
    full = analyze_full_building(info, include_wind=True, use_wall_layout=True)

    for fb in full.frame_bundles.values():
        jt_checks = verify_joint_equilibrium(fb, "ULS-1")
        assert len(jt_checks) > 0
        assert all(j.ok for j in jt_checks)
        assert max(abs(j.err_Mz_kNm) for j in jt_checks) <= 0.01


def test_fem_story_shear_equilibrium_matches_wind_loads():
    """Lớp 5b: Kiểm chứng tổng lực cắt cột từng tầng khớp 100% tổng lực gió từ tầng đó lên mái."""
    from core.analysis.building_analysis import analyze_full_building
    from core.analysis.verification import pick_wind_audit_combo, verify_story_shear_equilibrium
    from models.project_model import ProjectInfo

    info = ProjectInfo()
    info.ensure_story_layouts()
    full = analyze_full_building(info, include_wind=True, use_wall_layout=True)

    for fb in full.frame_bundles.values():
        w_combo = pick_wind_audit_combo(fb)
        sh_checks = verify_story_shear_equilibrium(fb, w_combo)
        assert len(sh_checks) == info.num_stories + (1 if info.soil.foundation_neck_height_m > 1e-4 else 0)
        assert all(s.ok for s in sh_checks)
        assert any(abs(s.sum_wind_above_kN) > 0.1 for s in sh_checks)


def test_detailed_frame_calc_memo_contains_7_sections_and_formulas():
    """Kiểm chứng thuyết minh tính nội lực mới có đủ 7 phần, độ cứng EA/EI, công thức x0/M_max^+ và 6 lớp audit."""
    from core.analysis.building_analysis import analyze_full_building
    from models.project_model import ProjectInfo
    from utils.calc_notes import build_frame_calc_memo

    info = ProjectInfo()
    info.ensure_story_layouts()
    full = analyze_full_building(info, include_wind=True, use_wall_layout=True)
    y_bundle = next(fb for k, fb in full.frame_bundles.items() if "dọc Y" in k)

    memo = build_frame_calc_memo(info, y_bundle, full_building=full)
    assert "1. **Cơ sở lý thuyết FEM 2D" in memo
    assert "EI =" in memo and "EA =" in memo
    assert "đảo trục" in memo
    assert "2. **Công thức & Thay số Chất tải trọng" in memo
    assert "3. **Bảng tổ hợp tải trọng áp dụng" in memo
    assert "4. **Cực trị nội lực bao" in memo
    assert "x_0 =" in memo
    assert "6. **Bằng chứng kiểm chứng độc lập 6 lớp" in memo
    assert "Lớp 1" in memo and "Lớp 6" in memo
    assert "**7. Giải thích ký hiệu" in memo


def test_word_export_includes_6_layer_audit_tables_and_clean_latex():
    """Kiểm chứng file Word xuất ra đủ bảng Benchmark 3.0.1, Nút khung 3.0d, Cắt gió 3.0e và không sót mã LaTeX."""
    import io

    from docx import Document

    from core.analysis.building_analysis import analyze_full_building
    from exporters.word_report_exporter import export_report_to_word_bytes
    from models.project_model import ProjectInfo
    from models.result_model import ProjectResults

    info = ProjectInfo()
    info.ensure_story_layouts()
    full = analyze_full_building(info, include_wind=True, use_wall_layout=True)
    first_bundle = next(iter(full.frame_bundles.values()))

    docx_bytes = export_report_to_word_bytes(
        info,
        ProjectResults(),
        boq_report=None,
        frame_bundle=first_bundle,
        building_analysis=full,
    )
    doc = Document(io.BytesIO(docx_bytes))
    full_text = "\n".join(p.text for p in doc.paragraphs)

    assert "Bảng 3.0.1. Kiểm chứng độc lập nhân giải FEM 2D" in full_text
    assert "Bảng 3.0d. Kiểm chứng cân bằng lực & mô men tại toàn bộ nút khung tự do" in full_text
    assert "Bảng 3.0e. Kiểm chứng cân bằng lực cắt gió cột theo mặt cắt tầng" in full_text
    assert "\\leftrightarrow" not in full_text
    assert "\\sin" not in full_text
    assert "\\frac" not in full_text
def test_brand_card_v1_free_notice_default_nguyengia_dark_and_no_quick_buttons():
    """Kiểm chứng giao diện mặc định Nguyễn Gia Dark, xóa 4 nút chuyển nhanh và đủ 5 dòng thông tin dưới logo."""
    import inspect

    from ui.ui_helpers import (
        APP_FREE_NOTICE,
        APP_VERSION,
        AUTHOR_COMPANY_LINE,
        AUTHOR_NAME,
        AUTHOR_PHONE,
        DEFAULT_THEME_KEY,
        THEME_PRESETS,
        build_brand_card_html,
        build_theme_css,
        get_logo_data_uri,
        render_brand_and_theme_sidebar,
    )

    assert DEFAULT_THEME_KEY == "nguyengia_dark"
    assert APP_VERSION == "V1.0"
    assert AUTHOR_COMPANY_LINE == "CTy TNHH Thiết Kế Và Thi Công Xây Dựng Nguyễn Gia"
    assert AUTHOR_NAME == "Giám Đốc. Kỹ Sư Nguyễn Quang Minh"
    assert AUTHOR_PHONE == "SĐT: 0988500255"
    assert APP_FREE_NOTICE == "Ứng Dụng Hoàn Toàn Miễn Phí Không Thu Phí Bản Quyền"

    # Mặc định build_theme_css() dùng màu nền của Nguyễn Gia Dark
    css_default = build_theme_css()
    assert THEME_PRESETS["nguyengia_dark"]["app_bg"] in css_default

    # Kiểm chứng đúng thứ tự 5 dòng dưới logo và không còn dòng "Tác giả:" cũ
    uri, _ = get_logo_data_uri()
    html = build_brand_card_html(uri)
    assert "Tác giả:" not in html
    expected_order = [
        AUTHOR_COMPANY_LINE,
        AUTHOR_NAME,
        AUTHOR_PHONE,
        APP_FREE_NOTICE,
        f"Phiên bản: {APP_VERSION}",
    ]
    positions = [html.index(txt) for txt in expected_order]
    assert positions == sorted(positions)

    # Đảm bảo đã bỏ hoàn toàn 4 nút chuyển nhanh trong sidebar
    src = inspect.getsource(render_brand_and_theme_sidebar)
    for removed_key in ("btn_q_dark", "btn_q_cad", "btn_q_light", "btn_q_ng"):
        assert removed_key not in src
def test_cad_style_load_transfer_plan_hatches_void_dp_and_mm_dims():
    """Kiểm chứng mặt bằng truyền tải 2D chuẩn CAD: gạch sọc hướng dầm, ô Trống X nét đứt, dầm phụ DP, dim mm & gộp trace."""
    import copy

    from core.analysis.load_transfer import build_full_load_transfer_report
    from models.project_model import ProjectInfo
    from utils.plotting import plot_load_transfer_plan

    info = ProjectInfo()
    info.stories[0].front_cantilever_m = 0.7
    info.stories[0].bay_modes["0-1"] = "Trống"
    info.ensure_story_layouts()

    dp = copy.deepcopy(info.stories[0].beams[0])
    dp.beam_id = "DP-CAD-1"
    dp.label = "DP1"
    dp.beam_type = "Dầm phụ"
    dp.is_secondary = True
    dp.active = True
    dp.b_mm = 150
    dp.h_mm = 300
    dp.x1_m = info.grid.x_coords_m[0]
    dp.x2_m = info.grid.x_coords_m[1]
    dp.y1_m = 0.5 * (info.grid.y_coords_m[0] + info.grid.y_coords_m[1])
    dp.y2_m = dp.y1_m
    info.stories[0].beams.append(dp)

    rep = build_full_load_transfer_report(info)
    fig_w = plot_load_transfer_plan(info, rep, story_index=0, view_mode="slab_to_beam", dark_bg=False)
    fig_d = plot_load_transfer_plan(info, rep, story_index=0, view_mode="slab_to_beam", dark_bg=True, show_load_values=True)

    assert fig_w.layout.paper_bgcolor == "#FFFFFF"
    assert fig_w.layout.plot_bgcolor == "#FFFFFF"
    assert fig_d.layout.paper_bgcolor == "#0B1120"
    assert len(fig_w.data) <= 10

    trace_names = {tr.name for tr in fig_w.data if getattr(tr, "name", None)}
    assert "Hướng gạch truyền tải (Sàn → Dầm)" in trace_names
    assert "Đường phân vùng 45° / 1 phương" in trace_names
    assert "Ô trống / Thông tầng" in trace_names
    assert "Hệ Dầm (DC / DD / DP)" in trace_names
    assert "Cột BTCT" in trace_names

    ann_texts = {ann.text for ann in fig_w.layout.annotations}
    assert "700" in ann_texts
    assert "DP1" in ann_texts
def test_step2_loads_only_and_step3_combinations_navigation():
    """Kiểm chứng Bước 2 chỉ giữ Tải trọng, Bước 3 đổi tên thành Tổ hợp & Phân tích Nội lực kèm bảng tổ hợp."""
    import inspect

    from ui.components.sidebar import STEPS
    from ui.pages import p2_loads, p3_analysis

    assert STEPS[1] == "2. Tải trọng"
    assert STEPS[2] == "3. Tổ hợp & Phân tích Nội lực"

    src_p2 = inspect.getsource(p2_loads)
    assert "Bảng Tổ hợp Tải trọng" not in src_p2
    assert "get_standard_combinations" not in src_p2

    src_p3 = inspect.getsource(p3_analysis)
    assert "Bảng Tổ hợp Tải trọng" in src_p3
    assert "plot_frame_load_diagram" in src_p3


def test_frame_load_diagram_all_basic_cases_and_cantilever():
    """Kiểm chứng sơ đồ tải trọng trên khung (TT, HT, Gió Trái/Phải, ULS-1, SLS-1) trên khung có ban công."""
    from core.analysis.beam_analysis import FrameBuildConfig, analyze_townhouse_frame
    from models.project_model import ProjectInfo
    from utils.plotting import plot_frame_load_diagram

    info = ProjectInfo()
    info.stories[1].front_cantilever_m = 1.2
    info.ensure_story_layouts()

    bundle_y = analyze_townhouse_frame(
        info,
        FrameBuildConfig(direction="Y", axis_index=0, include_wind=True, use_wall_layout=True),
    )

    for case_key in ("TT", "HT", "GIO_TRAI", "GIO_PHAI", "ULS-1", "SLS-1"):
        assert case_key in bundle_y.basic_load_cases
        fig_w = plot_frame_load_diagram(bundle_y, load_case=case_key, dark_bg=False)
        assert fig_w.layout.paper_bgcolor == "#FFFFFF"
        assert fig_w.layout.plot_bgcolor == "#FFFFFF"
        assert len(fig_w.data) >= 2

    # Kiểm chứng trace tải phân bố, lực nút và tải gió hiển thị đúng theo từng loại tải
    fig_tt = plot_frame_load_diagram(bundle_y, load_case="TT", dark_bg=False)
    tt_names = {tr.name for tr in fig_tt.data if getattr(tr, "name", None)}
    assert "Tải phân bố trên dầm (kN/m)" in tt_names
    assert "Lực tập trung nút cột (kN)" in tt_names

    fig_wl = plot_frame_load_diagram(bundle_y, load_case="GIO_TRAI", dark_bg=True)
    assert fig_wl.layout.paper_bgcolor == "#0B1120"
    wl_names = {tr.name for tr in fig_wl.data if getattr(tr, "name", None)}
    assert "Tải trọng Gió ngang (kN)" in wl_names
def test_grid_span_resize_syncs_all_beam_coords_and_wall_lengths():
    """Khóa lỗi đổi nhịp 3.8m -> 1.9m: tọa độ DC-E, chiều dài DD(D-E) và WallSegment phải tự cập nhật ngay."""
    from models.project_model import ProjectInfo

    info = ProjectInfo()
    info.ensure_story_layouts(force_reset=True)

    # Tùy chỉnh tiết diện dầm biên trước khi đổi nhịp để kiểm chứng không bị mất cấu hình
    bm_e_before = info.find_grid_beam(info.stories[0], "X", "E", 0)
    assert bm_e_before is not None and abs(bm_e_before.y1_m - 16.5) < 1e-3
    bm_e_before.b_mm, bm_e_before.h_mm = 250, 500

    # Đổi nhịp cuối phương Y từ 3.8m xuống 1.9m (giữ nguyên số nhịp = 4)
    info.grid.y_spans_m = [4.2, 4.0, 4.5, 1.9]
    info.ensure_story_layouts(force_reset=False)

    bm_e_after = info.find_grid_beam(info.stories[0], "X", "E", 0)
    bm_dd_last = info.find_grid_beam(info.stories[0], "Y", "1", 3)
    w_dd_last = next(w for w in info.stories[0].walls if w.segment_id == "Y-1-3")

    assert bm_e_after is not None and abs(bm_e_after.y1_m - 14.6) < 1e-3
    assert (bm_e_after.b_mm, bm_e_after.h_mm) == (250, 500)
    assert bm_dd_last is not None and abs(bm_dd_last.y2_m - 14.6) < 1e-3 and abs(bm_dd_last.length_m - 1.9) < 1e-3
    assert abs(w_dd_last.length_m - 1.9) < 1e-3


def test_tcvn_slab_transfer_modes_1way_2way_3edge_cantilever_and_plot():
    """Kiểm chứng 5 sơ đồ truyền tải TCVN bảo toàn 100% diện tích và thể hiện đúng 1P/2P/Công xôn trên bản vẽ."""
    from core.analysis.load_transfer import build_full_load_transfer_report, classify_and_split_panel
    from models.project_model import ProjectInfo
    from utils.plotting import plot_load_transfer_plan

    # 1. Bảo toàn 100% diện tích cho đủ 5 trường hợp đỡ cạnh
    cases = [
        ("2 phương (45°)", classify_and_split_panel(4.5, 4.2, True, True, True, True), 4.5 * 4.2),
        ("1 phương", classify_and_split_panel(4.5, 1.9, True, True, True, True), 4.5 * 1.9),
        ("1 phương", classify_and_split_panel(4.0, 4.0, True, True, False, False), 16.0),
        ("2 phương (3 cạnh)", classify_and_split_panel(4.5, 3.6, True, False, True, True), 4.5 * 3.6),
        ("2 phương (2 cạnh kề)", classify_and_split_panel(4.5, 3.6, True, False, True, False), 4.5 * 3.6),
        ("Công xôn (1 cạnh)", classify_and_split_panel(4.5, 1.2, False, True, False, False), 4.5 * 1.2),
    ]
    for expected_mode, (mode, ab, at, al, ar), expected_area in cases:
        assert mode == expected_mode
        assert abs((ab + at + al + ar) - expected_area) < 1e-6

    # 2. Bản vẽ 2D thể hiện rõ 1P (ô 4.5×1.9), 2P (ô 4.5×4.2), Công xôn (ban công) & mũi tên truyền tải
    info = ProjectInfo()
    info.grid.y_spans_m = [4.2, 4.0, 4.5, 1.9]
    info.stories[0].front_cantilever_m = 1.0
    info.ensure_story_layouts(force_reset=False)

    rep = build_full_load_transfer_report(info)
    assert rep.balance_ok is True
    fig = plot_load_transfer_plan(info, rep, story_index=0, view_mode="slab_to_beam", dark_bg=True)
    assert len(fig.data) <= 10
    trace_names = {tr.name for tr in fig.data if getattr(tr, "name", None)}
    assert "Mũi tên hướng truyền tải (1P / 2P / CX)" in trace_names

    ann_joined = " | ".join(ann.text for ann in fig.layout.annotations)
    assert "1P (r=2.37)" in ann_joined
    assert "2P (r=1.07)" in ann_joined
    assert "Công xôn" in ann_joined
    assert "1900" in ann_joined