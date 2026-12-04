"""Kiểm thử Đợt 26B: Truyền tải 4 cấp & FEM 2D/3D đồng bộ khi bỏ cột giữa và khi bật tọa độ lệch biên SSOT."""

from core.analysis.building_analysis import analyze_full_building
from core.analysis.load_transfer import build_full_load_transfer_report
from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.loads.dead_live_load import get_default_finishing_layers
from models.project_model import GridSystem, ProjectInfo


def test_load_transfer_and_fem_2d_3d_with_removed_mid_column():
    layers = get_default_finishing_layers()

    # 1. Mô hình đầy đủ 9 cột (lưới 2x2 nhịp 4.0m)
    info_full = ProjectInfo(grid=GridSystem(x_spans_m=[4.0, 4.0], y_spans_m=[4.0, 4.0]))
    info_full.stories = info_full.stories[:2]
    info_full.stories[-1].is_roof = True
    info_full.ensure_story_layouts()
    res2d_full = analyze_full_building(info_full, finishing_layers=layers, include_wind=True)

    # 2. Bỏ cột giữa 2-B -> còn 8 cột, dầm trên trục B & trục 2 vượt nhịp 8.0m
    info_cut = ProjectInfo(grid=GridSystem(x_spans_m=[4.0, 4.0], y_spans_m=[4.0, 4.0]))
    info_cut.stories = info_cut.stories[:2]
    info_cut.stories[-1].is_roof = True
    info_cut.ensure_story_layouts()
    info_cut.column_layout["2-B"]["active"] = False

    lt_cut = build_full_load_transfer_report(info_cut, finishing_layers=layers)
    assert lt_cut.balance_ok is True
    assert all(c.axis_id != "2-B" for c in lt_cut.column_story_items)
    assert len(lt_cut.foundation_items) == 8

    res2d_cut = analyze_full_building(info_cut, finishing_layers=layers, include_wind=True)
    assert all(c.axis_label != "2-B" for c in res2d_cut.all_column_envelopes)
    assert len(res2d_cut.all_support_envelopes) == 8

    # Khi bỏ cột giữa 2-B, mô-men dầm trên trục B phải tăng rõ rệt do vượt nhịp 8.0m thay vì 4.0m!
    max_m_full_b = max(
        b.M_mid_pos_kNm for b in res2d_full.all_beam_envelopes if "DC-B(" in b.member_id
    )
    max_m_cut_b = max(
        b.M_mid_pos_kNm for b in res2d_cut.all_beam_envelopes if "DC-B(" in b.member_id
    )
    assert max_m_cut_b > max_m_full_b * 1.4

    # 3. FEM 3D giải ổn định (không Singular Matrix), không tạo cột/gối tại 2-B
    res3d_cut = analyze_full_building_3d(
        info_cut, finishing_layers=layers, include_wind=True, res2d_ref=res2d_cut
    )
    assert all(c.axis_label != "2-B" for c in res3d_cut.all_column_envelopes)
    assert len(res3d_cut.all_support_envelopes) == 8
    assert res3d_cut.space_frame_summary["max_equilibrium_err_kN"] < 1.0


def test_fem_2d_and_3d_with_real_eccentric_column_coords():
    layers = get_default_finishing_layers()
    info = ProjectInfo(grid=GridSystem(x_spans_m=[4.5], y_spans_m=[4.0, 4.0]))
    info.stories = info.stories[:2]
    info.stories[-1].is_roof = True
    info.use_eccentric_fem_coords = True
    info.ensure_story_layouts()

    res2d = analyze_full_building(info, finishing_layers=layers, include_wind=True)
    # Cột biên 200x300 (h=300 dọc X -> mỗi bên dịch vào 0.15m) => nhịp tim-tim X = 4.50 - 0.30 = 4.20m
    bx_envs = [b for b in res2d.all_beam_envelopes if b.beam_type == "Dầm chính"]
    assert bx_envs and abs(bx_envs[0].span_m - 4.20) < 1e-3

    res3d = analyze_full_building_3d(info, finishing_layers=layers, include_wind=True, res2d_ref=res2d)
    bx_3d = [b for b in res3d.all_beam_envelopes if b.beam_type == "Dầm chính"]
    assert bx_3d and abs(bx_3d[0].span_m - 4.20) < 1e-3
    assert res3d.space_frame_summary["max_equilibrium_err_kN"] < 1.0
