"""Kiểm thử Lượt 2: Tích hợp đốt cột Cổ móng & thanh Đà kiềng vào FEM Bước 3, biểu đồ 2D và BBS."""

from core.analysis.beam_analysis import FrameBuildConfig, analyze_townhouse_frame
from core.analysis.building_analysis import analyze_full_building
from core.analysis.load_transfer import build_full_load_transfer_report
from core.rebar_bbs_generator import generate_project_bbs_items
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from utils.plotting import plot_frame_diagram, plot_frame_envelope_diagram, plot_frame_load_diagram


def test_fem_includes_foundation_neck_and_tie_beams_with_exact_balance():
    info = ProjectInfo()
    info.soil.foundation_neck_height_m = 1.2
    info.ensure_story_layouts(force_reset=True)

    lt = build_full_load_transfer_report(info)
    assert lt.balance_ok is True
    assert lt.balance_err_des_kN <= 0.1
    assert "BT cổ móng, GM & đà kiềng" in lt.source_totals_des_kN
    assert lt.source_totals_des_kN["BT cổ móng, GM & đà kiềng"] > 0.0

    full = analyze_full_building(info, include_wind=True, use_wall_layout=True)
    assert full.foundation_neck_height_m == 1.2
    assert full.lt_vs_fem_diff_pct < 0.05

    n_axes = len(info.grid.x_labels) * len(info.grid.y_labels)
    # Cột thân vẫn đúng số lượng n_axes * num_stories (không bị đếm nhầm Cổ móng)
    assert len(full.all_column_envelopes) == n_axes * info.num_stories
    # Cổ móng tách riêng đủ mọi trục và hợp nhất 2 phương X-Y
    assert len(full.all_neck_column_envelopes) == n_axes
    assert all(c.story_name == "Cổ móng" and abs(c.height_m - 1.2) < 1e-3 for c in full.all_neck_column_envelopes)
    assert all(c.N_max_kN > 0.0 and c.Mx_max_kNm >= 0.0 and c.My_max_kNm >= 0.0 for c in full.all_neck_column_envelopes)

    # Giằng móng & Đà kiềng đủ mọi nhịp X và Y và có nội lực thực tế
    expected_segs = len(info.grid.y_labels) * len(info.grid.x_spans_m) + len(info.grid.x_labels) * len(info.grid.y_spans_m)
    assert len(full.all_tie_beam_envelopes) >= expected_segs
    assert all(b.beam_type in ("Đà kiềng", "Giằng móng") and b.V_max_kN > 0.0 for b in full.all_tie_beam_envelopes)

    # Kiểm tra nút ngàm nằm đúng tại y = -1.2m và không có lực gió tại y <= 0
    bundle = next(iter(full.frame_bundles.values()))
    base_nodes = [n for n in bundle.nodes if any(n.restraints)]
    assert len(base_nodes) >= 2
    assert all(abs(n.y_m - (-1.2)) < 1e-3 for n in base_nodes)
    wind_cases = [v for v in bundle.basic_load_cases.values() if v.get("is_wind")]
    assert len(wind_cases) >= 1
    for w_case in wind_cases:
        w_nodal = w_case["nodal"]
        for n in bundle.nodes:
            if n.y_m <= 1e-6:
                assert abs(w_nodal[n.id][0]) < 1e-9

    # Kiểm tra cả 3 hàm vẽ khung 2D không bị cắt mất cổ móng
    fig1 = plot_frame_diagram(bundle.nodes, bundle.members, bundle.combo_solutions["ULS-1"], "M")
    fig2 = plot_frame_envelope_diagram(bundle, "M")
    fig3 = plot_frame_load_diagram(bundle, "ULS-1")
    for fig in (fig1, fig2, fig3):
        y_rng = fig.layout.yaxis.range
        assert y_rng is not None and y_rng[0] < -1.2


def test_zero_neck_height_disables_neck_level_cleanly():
    info = ProjectInfo()
    info.soil.foundation_neck_height_m = 0.0
    info.ensure_story_layouts(force_reset=True)

    bundle = analyze_townhouse_frame(info, FrameBuildConfig(direction="X", axis_index=0))
    assert bundle.foundation_neck_height_m == 0.0
    assert bundle.neck_column_envelopes == []
    # Khi H_cổ = 0: khử trùng Đà kiềng tại các nhịp đã có Giằng móng (không còn Đà kiềng trùng cao độ)
    assert all(b.beam_type == "Giằng móng" for b in bundle.tie_beam_envelopes)
    base_nodes = [n for n in bundle.nodes if any(n.restraints)]
    assert all(abs(n.y_m) < 1e-6 for n in base_nodes)


def test_bbs_starter_bar_length_tracks_neck_height():
    info = ProjectInfo()
    info.ensure_story_layouts(force_reset=True)
    res = ProjectResults()
    res.foundation_results = [
        {"foundation_id": "M1", "axis_label": "1-A", "foundation_type": "Móng đơn", "B_m": 1.6, "L_m": 1.6, "H_m": 0.5, "As_req_x_mm2": 800, "As_req_y_mm2": 800}
    ]
    info.soil.foundation_neck_height_m = 0.8
    bbs_short = generate_project_bbs_items(info, res)
    info.soil.foundation_neck_height_m = 1.6
    bbs_tall = generate_project_bbs_items(info, res)

    st_short = next(b for b in bbs_short if "Thép chờ cổ cột" in str(b.position_note))
    st_tall = next(b for b in bbs_tall if "Thép chờ cổ cột" in str(b.position_note))
    assert st_tall.bar_length_mm - st_short.bar_length_mm == 800
