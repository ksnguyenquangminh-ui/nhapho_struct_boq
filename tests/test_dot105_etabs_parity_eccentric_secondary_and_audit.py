"""Kiểm thử hồi quy Đợt 105: Chuẩn hóa độ chính xác 3D 6-DOF ngang tầm ETABS/SAP2000 & Đồng nhất Bước 1-2-3.

1. Khắc phục triệt để lỗi tách trục mức âm (L-1-2-E) trong Rigid Offset làm bùng nổ chuyển vị & mô-men cột/đà kiềng.
2. Bảo toàn 100% tải đứng (cả Tĩnh tải & Hoạt tải) Bước 2 <-> FEM 3D (< 0.10%) khi có Dầm phụ (DP), Console (DCX), Môi (DM).
3. Kiểm chứng thay số 12×12 Dầm/Cột & Cân bằng nút 6-DOF (space_frame_audit_report) đạt chuẩn tuyệt đối khi bật Rigid Offset & End Releases.
4. Hiển thị đúng quy mô nút/thanh giải thực tế (solve_nodes/solve_members) khi bật Cột ngắn H/2.
"""

from __future__ import annotations

from core.analysis.building_analysis import analyze_full_building
from core.analysis.load_transfer import build_full_load_transfer_report
from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.analysis.space_frame_audit_report import (
    build_3d_beam_hand_check,
    build_3d_column_hand_check,
    build_3d_joint_equilibrium_check,
    pick_default_3d_combo,
    pick_governing_3d_beam_id,
    pick_governing_3d_col_id,
)
from models.project_model import ProjectInfo, StoryBeam


def test_dot105_eccentric_rigid_offset_no_explosion_and_matches_2d_scale() -> None:
    info = ProjectInfo(project_name="Dot105_Eccentric_4F")
    info.ensure_story_layouts()
    info.use_eccentric_fem_coords = True

    res2d = analyze_full_building(info, include_wind=True, include_seismic=False)
    res3d = analyze_full_building_3d(info, res2d_ref=res2d, include_wind=True, include_seismic=False)
    sp = res3d.space_frame_summary or {}
    sfm = res3d.space_frame_model or {}

    # 1. Không còn cổ móng bị gán lệch tâm ảo (-4.35, -16.4) gây nổ chuyển vị 878mm
    for m in sfm.get("solve_members") or []:
        for v in (*m.ecc_i_m, *m.ecc_j_m):
            assert abs(float(v)) <= 0.35, f"Phần tử {m.id} có Rigid Offset bất thường: {m.ecc_i_m} / {m.ecc_j_m}"

    assert res3d.max_drift_x_mm < 65.0, f"Chuyển vị X 3D bất thường: {res3d.max_drift_x_mm} mm"
    assert res3d.max_drift_y_mm < 25.0, f"Chuyển vị Y 3D bất thường: {res3d.max_drift_y_mm} mm"
    assert res3d.lt_vs_fem_diff_pct < 0.10
    assert float(sp.get("max_equilibrium_err_kN", 99.0)) < 1e-3

    # 2. Kiểm chứng 12×12 dầm/cột & Cân bằng nút 6-DOF đều PASS kể cả khi bật Rigid Offset
    c_def = pick_default_3d_combo(sfm, "ULS-1")
    hc_bm = build_3d_beam_hand_check(sfm, pick_governing_3d_beam_id(sfm, c_def), c_def)
    hc_col = build_3d_column_hand_check(sfm, pick_governing_3d_col_id(sfm, c_def), c_def)
    hc_jnt = build_3d_joint_equilibrium_check(sfm, c_def)
    assert hc_bm["ok"] is True and hc_bm["max_err"] < 0.05
    assert hc_col["ok"] is True and hc_col["max_err"] < 0.05
    assert hc_jnt["ok"] is True and hc_jnt["free_dof_err"] < 0.01


def test_dot105_harsh_irregular_step1_2_3_full_conservation_and_etabs_behavior() -> None:
    info = ProjectInfo(project_name="Dot105_Harsh_Irregular")
    info.ensure_story_layouts()
    info.use_eccentric_fem_coords = True
    info.stairwell.enabled = True
    info.elevator.enabled = True
    info.elevator.inside_stair_u3 = False
    info.elevator.bay_ix = 0
    info.elevator.bay_iy = 0

    W = round(float(info.grid.total_width_m), 3)
    xs, ys = info.grid.x_coords_m, info.grid.y_coords_m
    ymid = round(0.5 * (ys[0] + ys[1]), 3)

    for si in (0, 1):
        st = info.stories[si]
        st.front_cantilever_m = 1.2
        st.beams.extend([
            StoryBeam(f"DP-105-{si}", "DP1", "Dầm phụ", xs[0], ymid, xs[-1], ymid, 200, 350, True, True, "Dầm giữa", end_release="pin_pin"),
            StoryBeam(f"DCX-105-{si}A", "DCX1", "Dầm console", 0.10, 0.0, 0.10, -1.20, 200, 350, True, True, "Dầm giữa", end_release="cantilever"),
            StoryBeam(f"DCX-105-{si}B", "DCX2", "Dầm console", round(W - 0.10, 3), 0.0, round(W - 0.10, 3), -1.20, 200, 350, True, True, "Dầm giữa", end_release="cantilever"),
            StoryBeam(f"DM-105-{si}", "DM1", "Dầm môi", 0.0, -1.125, W, -1.125, 150, 250, True, True, "Dầm giữa", end_release="pin_pin"),
        ])

    lt = build_full_load_transfer_report(info)
    assert abs(lt.total_source_des_kN - lt.total_at_foundations_des_kN) < 0.05

    res2d = analyze_full_building(info, include_wind=True, include_seismic=True)
    res3d = analyze_full_building_3d(info, res2d_ref=res2d, include_wind=True, include_seismic=True)
    sfm = res3d.space_frame_model or {}

    # Bảo toàn tải đứng Bước 2 <-> FEM 3D dưới 0.10% (trước Đợt 105 bị lệch 1.21%)
    assert res3d.lt_vs_fem_diff_pct < 0.10, f"Độ lệch LT<->3D còn cao: {res3d.lt_vs_fem_diff_pct}%"
    assert res3d.max_drift_x_mm < 80.0
    assert float((res3d.space_frame_summary or {}).get("max_equilibrium_err_kN", 99.0)) < 1e-3

    # Kiểm chứng khớp hoàn hảo M_end = 0 trên DP1 & DM1
    sol1 = sfm["combo_solutions"]["ULS-1"]
    for mid in ("DP1-T1", "DM1-T1"):
        mf = sol1.member_forces[mid]
        assert abs(mf.M_left_kNm) < 1e-2 and abs(mf.M_right_kNm) < 1e-2

    # Hand-check 12×12 & cân bằng nút 6-DOF PASS
    hc_bm = build_3d_beam_hand_check(sfm, pick_governing_3d_beam_id(sfm, "ULS-1"), "ULS-1")
    hc_col = build_3d_column_hand_check(sfm, pick_governing_3d_col_id(sfm, "ULS-1"), "ULS-1")
    hc_jnt = build_3d_joint_equilibrium_check(sfm, "ULS-1")
    assert hc_bm["ok"] is True
    assert hc_col["ok"] is True
    assert hc_jnt["ok"] is True


def test_dot105_basement_short_col_eccentric_summary_and_audit_pass() -> None:
    info = ProjectInfo(project_name="Dot105_Basement_ShortCol")
    info.ensure_story_layouts()
    info.basement.enabled = True
    info.basement.mode = "ban_ham"
    info.basement.clear_height_m = 2.4
    info.basement.buried_depth_m = 1.6
    info.elevator.enabled = True
    info.elevator.shaft_type = "vach_btct"
    info.stairwell.enabled = True
    info.use_eccentric_fem_coords = True
    info.enable_short_column_fem_3d = True

    res2d = analyze_full_building(info, include_wind=True, include_seismic=True)
    res3d = analyze_full_building_3d(info, res2d_ref=res2d, include_wind=True, include_seismic=True)
    sp = res3d.space_frame_summary or {}
    sfm = res3d.space_frame_model or {}

    # Quy mô báo cáo đúng với solve_nodes / solve_members khi có cột ngắn H/2
    assert sp["n_nodes"] == len(sfm["solve_nodes"]) > 60
    assert sp["n_members"] == len(sfm["solve_members"]) > 115
    assert res3d.lt_vs_fem_diff_pct < 0.10
    assert res3d.max_drift_x_mm < 40.0

    # Không bùng nổ mô-men dầm / lực dọc cột như trước Đợt 105
    max_bm_m = max(max(abs(b.M_left_neg_kNm), abs(b.M_right_neg_kNm), abs(b.M_mid_pos_kNm)) for b in res3d.all_beam_envelopes)
    max_col_n = max(c.N_max_kN for c in res3d.all_column_envelopes)
    assert max_bm_m < 350.0, f"M_dầm 3D bất thường: {max_bm_m} kNm"
    assert max_col_n < 1500.0, f"N_cột 3D bất thường: {max_col_n} kN"

    hc_bm = build_3d_beam_hand_check(sfm, pick_governing_3d_beam_id(sfm, "ULS-1"), "ULS-1")
    hc_col = build_3d_column_hand_check(sfm, pick_governing_3d_col_id(sfm, "ULS-1"), "ULS-1")
    hc_jnt = build_3d_joint_equilibrium_check(sfm, "ULS-1")
    assert hc_bm["ok"] is True
    assert hc_col["ok"] is True
    assert hc_jnt["ok"] is True
