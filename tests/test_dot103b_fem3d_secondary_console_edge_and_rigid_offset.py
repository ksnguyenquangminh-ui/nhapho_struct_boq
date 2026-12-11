"""Kiểm thử hồi quy Đợt 103B:
1. Lắp trực tiếp 2 Dầm console (DP1, DP2 — cantilever) + 1 Dầm môi (DM3 — pin_pin) vào ma trận 3D 6-DOF:
   - DM3 có M_left_neg = M_right_neg = 0 (Pin-Pin thực trong ma trận độ cứng 3D), M_mid_pos > 0.
   - DP1, DP2 nhận mô-men ngàm âm thực từ chính nó + phản lực đầu mút của DM3; cân bằng lực 3D < 0.05 kN.
2. Dầm phụ nội ô (DP-MID) tự chia nhỏ (sub-mesh) dầm khung đỡ, bảo toàn tổng lực đứng 3D vs Bước 2 (không đếm trùng),
   và gán fixed_fixed gây mô-men xoắn T_max lên dầm đỡ lớn hơn rõ rệt so với gán pin_pin.
3. Chế độ `use_eccentric_fem_coords=True` giữ toàn bộ thanh dầm lưới 3D thẳng hàng trực giao (không bẻ xéo khi cột biên
   khác kích thước), đồng thời áp ma trận Rigid Offset (T_off) sinh đúng mô-men xoắn dầm biên đổi bề rộng (350x400 ↔ 200x350).
"""

from __future__ import annotations

from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.analysis.space_frame_setup import _prepare_space_frame_3d_context
from models.project_model import ProjectInfo, StoryBeam


def _get_uls1_sol(res3d):
    sf = getattr(res3d, "space_frame_model", None) or {}
    return sf["combo_solutions"]["ULS-1"]


def test_dot103b_fem3d_console_and_pin_edge_beam_direct_matrix() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()
    W, L = round(float(info.grid.total_width_m), 3), round(float(info.grid.total_length_m), 3)
    info.stories[0].beams.extend(
        [
            StoryBeam("DP-0-1", "DP1", "Dầm console", 0.1, L, 0.1, round(L + 1.2, 3), 200, 350, True, True, "Dầm giữa", end_release="cantilever"),
            StoryBeam("DP-0-2", "DP2", "Dầm console", round(W - 0.1, 3), L, round(W - 0.1, 3), round(L + 1.2, 3), 200, 350, True, True, "Dầm giữa", end_release="cantilever"),
            StoryBeam("DM-0-3", "DM3", "Dầm môi", 0.0, round(L + 1.1, 3), W, round(L + 1.1, 3), 200, 350, True, True, "Dầm giữa", end_release="pin_pin"),
        ]
    )

    res3d = analyze_full_building_3d(info, include_wind=False, include_seismic=False)
    sol_uls1 = _get_uls1_sol(res3d)
    assert sol_uls1.equilibrium_err_kN < 0.05

    env_by_base = {b.base_label: b for b in res3d.all_beam_envelopes if b.story_name == info.stories[0].name}
    assert "DP1" in env_by_base and "DP2" in env_by_base and "DM3" in env_by_base

    dm3 = env_by_base["DM3"]
    dp1 = env_by_base["DP1"]
    assert "(3D)" in dm3.governing_combo
    assert "(3D)" in dp1.governing_combo
    assert dm3.M_left_neg_kNm == 0.0 and dm3.M_right_neg_kNm == 0.0
    assert dm3.M_mid_pos_kNm > 1.0
    assert max(dp1.M_left_neg_kNm, dp1.M_right_neg_kNm) > 2.0
    assert dp1.V_max_kN > 2.0


def test_dot103b_interior_secondary_beam_submesh_torsion_and_conservation() -> None:
    def _run_with_release(rel_mode: str):
        info = ProjectInfo()
        info.ensure_story_layouts()
        W = round(float(info.grid.total_width_m), 3)
        y_mid = round(0.5 * (info.grid.y_coords_m[0] + info.grid.y_coords_m[1]), 3)
        info.stories[0].beams.append(
            StoryBeam("DP-MID", "DP-Mid", "Dầm phụ", 0.0, y_mid, W, y_mid, 200, 350, True, True, "Dầm giữa", end_release=rel_mode)
        )
        return analyze_full_building_3d(info, include_wind=False, include_seismic=False)

    res_pin = _run_with_release("pin_pin")
    res_fix = _run_with_release("fixed_fixed")

    sol_pin = _get_uls1_sol(res_pin)
    sol_fix = _get_uls1_sol(res_fix)
    assert sol_pin.equilibrium_err_kN < 0.05
    assert sol_fix.equilibrium_err_kN < 0.05
    tot_lt_sup = sum(float(r.N_lt_des_kN) for r in (res_pin.all_support_envelopes or []))
    if tot_lt_sup > 1e-3:
        assert abs(sol_pin.total_base_Rz_kN - tot_lt_sup) / tot_lt_sup * 100.0 < 2.5
    assert abs(sol_pin.total_base_Rz_kN - sol_fix.total_base_Rz_kN) < 1.0

    dp_pin = next(b for b in res_pin.all_beam_envelopes if b.base_label == "DP-Mid")
    dp_fix = next(b for b in res_fix.all_beam_envelopes if b.base_label == "DP-Mid")
    assert "(3D)" in dp_pin.governing_combo and "(3D)" in dp_fix.governing_combo
    assert dp_pin.M_left_neg_kNm == 0.0 and dp_pin.M_right_neg_kNm == 0.0
    assert dp_fix.M_left_neg_kNm > 1.0 and dp_fix.M_right_neg_kNm > 1.0
    assert dp_pin.M_mid_pos_kNm > dp_fix.M_mid_pos_kNm

    sup_pin = next(b for b in res_pin.all_beam_envelopes if b.base_label == "DD-1(A-B)" and b.story_name == "Tầng 1")
    sup_fix = next(b for b in res_fix.all_beam_envelopes if b.base_label == "DD-1(A-B)" and b.story_name == "Tầng 1")
    assert sup_fix.T_max_kNm > sup_pin.T_max_kNm + 0.2


def test_dot103b_eccentric_mode_keeps_orthogonal_nodes_and_applies_rigid_offsets() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()
    info.use_eccentric_fem_coords = True
    # Cột biên trục 1 có kích thước khác nhau (1-A: 200x300, 1-B: 250x400) + dầm biên đổi bề rộng (350x400 kề 200x350)
    info.stories[0].column_sections["1-B"] = [250, 400]
    b_step = next(b for b in info.stories[0].beams if b.beam_id == "BY-1-1")
    b_step.b_mm = 350
    b_step.h_mm = 400

    ctx = _prepare_space_frame_3d_context(info, include_wind=False, include_seismic=False)
    assert ctx["ecc_3d_applied_count"] > 0

    # Toàn bộ thanh dầm lưới 3D phải 100% trực giao (không bị bẻ xéo theo tâm cột lệch biên)
    n_map = ctx["node_by_id"]
    for m in ctx["members"]:
        if m.member_type == "beam":
            ni, nj = n_map[m.node_i], n_map[m.node_j]
            if str(m.axis_dir).upper() == "X":
                assert abs(ni.y_m - nj.y_m) < 1e-6, f"Dầm X {m.id} bị xéo Y: {ni.y_m} vs {nj.y_m}"
            else:
                assert abs(ni.x_m - nj.x_m) < 1e-6, f"Dầm Y {m.id} bị xéo X: {ni.x_m} vs {nj.x_m}"

    res3d = analyze_full_building_3d(info, include_wind=False, include_seismic=False)
    sol_uls1 = _get_uls1_sol(res3d)
    assert sol_uls1.equilibrium_err_kN < 0.05
    b_env = next(b for b in res3d.all_beam_envelopes if b.base_label == "DD-1(B-C)" and b.story_name == "Tầng 1")
    assert b_env.T_max_kNm > 0.05
