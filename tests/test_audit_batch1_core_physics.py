"""Kiểm thử hồi quy Đợt 1 — Vá 5 lỗi tính toán lõi (Cột cấy 3D, Hố pit dưới hầm, Gió bán hầm, Móng-Hầm, Khử trùng vách hầm)."""

from __future__ import annotations

from core.analysis.building_analysis import analyze_full_building
from core.analysis.load_transfer import build_full_load_transfer_report
from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.design.basement_design import design_basement_system
from core.design.elevator_design import design_elevator_system
from core.loads.wind_load import calc_semi_basement_wind_load, calc_wind_loads_by_story
from models.project_model import PlantedColumnConfig, ProjectInfo


def test_batch1_planted_column_live_load_preserved_in_fem_3d():
    info_no_pc = ProjectInfo()
    info_no_pc.ensure_story_layouts(force_reset=True)
    res2d_0 = analyze_full_building(info_no_pc, include_wind=False)
    res3d_0 = analyze_full_building_3d(info_no_pc, res2d_ref=res2d_0, include_wind=False)

    info_pc = ProjectInfo()
    info_pc.ensure_story_layouts(force_reset=True)
    tr_axis = info_pc.grid.y_labels[1]
    info_pc.planted_columns = [
        PlantedColumnConfig(
            col_id="CC-1",
            enabled=True,
            transfer_story_index=0,
            end_story_index=len(info_pc.stories) - 1,
            beam_direction="X",
            axis_label=tr_axis,
            span_index=0,
            pos_ratio=0.5,
            b_mm=250,
            h_mm=300,
            trib_area_m2=14.0,
            extra_gk_kN=0.0,
            extra_qk_kN=35.0,
        )
    ]
    res2d_1 = analyze_full_building(info_pc, include_wind=False)
    res3d_1 = analyze_full_building_3d(info_pc, res2d_ref=res2d_1, include_wind=False)

    # 1. Tổng phản lực đứng ULS-1 trong 3D phải tăng đúng bằng tải cột cấy (cả tĩnh tải lẫn hoạt tải)
    sum_n0 = sum(r.N_max_kN for r in res3d_0.all_support_envelopes)
    sum_n1 = sum(r.N_max_kN for r in res3d_1.all_support_envelopes)
    pc_ld = info_pc.calc_planted_column_base_loads(info_pc.planted_columns[0])
    expected_delta = pc_ld["g_des_kN"] + pc_ld["q_des_kN"]
    assert (sum_n1 - sum_n0) >= 0.90 * expected_delta, (
        f"3D thiếu tải cột cấy: delta={sum_n1 - sum_n0:.1f} vs expected={expected_delta:.1f}"
    )

    # 2. Thanh dầm chuyển tại tầng 1 trục Y[1] nhịp 0 phải tăng mạnh M_mid_pos nhờ lực tập trung cột cấy
    st0_name = info_pc.stories[0].name
    x0_lbl, x1_lbl = info_pc.grid.x_labels[0], info_pc.grid.x_labels[1]
    span_tag = f"({x0_lbl}-{x1_lbl})"
    bm0 = next(
        b for b in res3d_0.all_beam_envelopes
        if b.story_name == st0_name and b.beam_type == "Dầm chính" and (
            str(b.axis_label) == str(tr_axis) or f"-{tr_axis}(" in b.member_id
        ) and span_tag in b.member_id
    )
    bm1 = next(b for b in res3d_1.all_beam_envelopes if b.member_id == bm0.member_id)
    assert bm1.M_mid_pos_kNm > bm0.M_mid_pos_kNm + 20.0

    # 3. Kiểm tra trực tiếp trường hợp HT toàn phần 3D giữ đủ tải tập trung hoạt tải cột cấy trên dầm chuyển
    sf_data = getattr(res3d_1, "space_frame_3d", None) or {}
    ht_pts = ((sf_data.get("basic_load_cases") or {}).get("HT") or {}).get("points") or {}
    if ht_pts:
        assert bm1.member_id in ht_pts
        assert sum(p for _, p in ht_pts[bm1.member_id]) >= 0.90 * pc_ld["q_des_kN"]


def test_batch1_elevator_pit_under_basement_accounts_for_real_groundwater_and_soil_depth():
    info_no_bm = ProjectInfo()
    info_no_bm.ensure_story_layouts(force_reset=True)
    info_no_bm.soil.groundwater_depth_m = 2.0
    info_no_bm.elevator.enabled = True
    info_no_bm.elevator.shaft_type = "vach_btct"
    info_no_bm.elevator.pit_depth_m = 1.4
    ev_no_bm = design_elevator_system(info_no_bm)
    assert ev_no_bm.pit_buoyancy_kN == 0.0

    info_bm = ProjectInfo()
    info_bm.ensure_story_layouts(force_reset=True)
    info_bm.soil.groundwater_depth_m = 2.0
    info_bm.basement.enabled = True
    info_bm.basement.mode = "ham_chim"
    info_bm.basement.clear_height_m = 2.8
    info_bm.basement.buried_depth_m = 2.8
    info_bm.basement.bottom_slab_mm = 350
    info_bm.elevator.enabled = True
    info_bm.elevator.shaft_type = "vach_btct"
    info_bm.elevator.pit_depth_m = 1.4
    ev_bm = design_elevator_system(info_bm)

    assert ev_bm.pit_buoyancy_kN > 60.0
    assert ev_bm.pit_wall_pressure_kPa > ev_no_bm.pit_wall_pressure_kPa + 20.0
    assert ev_bm.total_shaft_height_m > ev_no_bm.total_shaft_height_m + 2.5

    lt = build_full_load_transfer_report(info_bm)
    assert lt.balance_ok is True
    assert lt.balance_err_des_kN <= 0.1


def test_batch1_semi_basement_wind_load_increases_with_above_ground_height():
    info_std = ProjectInfo()
    info_std.ensure_story_layouts(force_reset=True)
    wx_std = calc_wind_loads_by_story(info_std, direction="X")
    assert calc_semi_basement_wind_load(info_std, direction="X") is None

    info_deep = ProjectInfo()
    info_deep.ensure_story_layouts(force_reset=True)
    info_deep.basement.enabled = True
    info_deep.basement.mode = "ham_chim"
    info_deep.basement.clear_height_m = 2.8
    info_deep.basement.buried_depth_m = 2.8
    wx_deep = calc_wind_loads_by_story(info_deep, direction="X")
    assert info_deep.get_basement_above_ground_m() == 0.0
    assert wx_deep[0].elevation_m == wx_std[0].elevation_m
    assert calc_semi_basement_wind_load(info_deep, direction="X") is None

    info_semi = ProjectInfo()
    info_semi.ensure_story_layouts(force_reset=True)
    info_semi.basement.enabled = True
    info_semi.basement.mode = "ban_ham"
    info_semi.basement.clear_height_m = 2.8
    info_semi.basement.buried_depth_m = 1.4
    assert abs(info_semi.get_basement_above_ground_m() - 1.4) < 1e-6

    wx_semi = calc_wind_loads_by_story(info_semi, direction="X")
    assert abs(wx_semi[0].elevation_m - (wx_std[0].elevation_m + 1.4)) < 1e-6
    assert sum(r.force_k_kN for r in wx_semi) > sum(r.force_k_kN for r in wx_std)
    w_bm_top = calc_semi_basement_wind_load(info_semi, direction="X")
    assert w_bm_top is not None
    assert w_bm_top.force_k_kN > 0.0
    assert abs(w_bm_top.elevation_m - 1.4) < 1e-6


def test_batch1_effective_foundation_embedment_and_basement_no_wall_double_count():
    info = ProjectInfo()
    info.ensure_story_layouts(force_reset=True)
    info.soil.foundation_depth_m = 1.5
    assert info.get_effective_foundation_embedment_m() == 1.5

    info.basement.enabled = True
    info.basement.mode = "ham_chim"
    info.basement.clear_height_m = 2.8
    info.basement.buried_depth_m = 2.8
    info.basement.bottom_slab_mm = 350
    info.basement.water_table_depth_m = 1.0

    info.soil.foundation_depth_m = 4.0
    assert abs(info.get_effective_foundation_embedment_m() - 1.2) < 1e-6

    lt = build_full_load_transfer_report(info)
    bm_res = design_basement_system(info, lt_report=lt)
    W = info.grid.total_width_m
    L = info.grid.total_length_m
    A_out = (W + 0.5) * (L + 0.5)
    tot_bldg_des = max(lt.total_at_t1_cols_des_kN, lt.total_at_t1_cols_std_kN * 1.18)
    g_bot_lean = 25.0 * (A_out * 0.35) + 22.0 * ((W + 0.7) * (L + 0.7) * 0.10)
    expected_no_double = (tot_bldg_des + 1.10 * g_bot_lean) / A_out
    assert abs(bm_res.slab_soil_pressure_des_kPa - expected_no_double) < 0.5