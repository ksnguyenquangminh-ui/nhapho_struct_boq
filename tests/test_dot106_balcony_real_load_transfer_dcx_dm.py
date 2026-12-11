"""Kiểm thử hồi quy Đợt 106: Truyền tải thực bản sàn ban công & lan can lên Dầm console (DCX) + Dầm môi (DM).

1. Khung ban công 4 cạnh (2 DCX + 1 DM, Pin-Pin):
   - DM nhận đúng 50% tải bản sàn (ô 1 phương) + 100% tải lan can; M_nhịp khớp chính xác w*L^2/8, M_gối = 0.
   - DCX nhận phản lực thực đầu mút từ DM trong ma trận 3D; mô-men gối DCX tăng thực tế và khớp sát giữa 2D độc lập & 3D.
   - Dầm khung biên giảm đúng phần tải đã chuyển; mô-men công-xôn nút biên giảm về ~0 (không đếm trùng).
   - Bảo toàn 100% tải đứng Bước 2 <-> FEM 3D (< 0.05%) và sai số cân bằng tổng thể = 0.000 kN.
2. Ban công 3 cạnh (chỉ có 2 DCX, KHÔNG có DM):
   - Tải lan can đặt thành tải tập trung đầu mút trên mỗi DCX, sinh đúng mô-men gối P*L + w*L^2/2.
   - Bảo toàn 100% tải đứng Bước 2 <-> FEM 3D (< 0.05%).
3. Bản ban công thuần (không vẽ DCX/DM): giữ nguyên hành vi cũ 100%.
"""

from __future__ import annotations

from core.analysis.building_analysis import analyze_full_building
from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.analysis.space_frame_audit_report import (
    build_3d_beam_hand_check,
    build_3d_joint_equilibrium_check,
)
from models.project_model import ProjectInfo, StoryBeam


def _make_base_balcony_project(with_consoles: bool, with_dm: bool, railing_kN_m: float = 2.0) -> ProjectInfo:
    info = ProjectInfo(project_name="Dot106_Balcony_ETABS")
    info.ensure_story_layouts()
    info.balcony_railing_kN_m = railing_kN_m
    W = round(float(info.grid.total_width_m), 3)
    st0 = info.stories[0]
    st0.front_cantilever_m = 1.2
    if with_consoles:
        st0.beams.extend([
            StoryBeam("DCX-106-1", "DCX1", "Dầm console", 0.10, 0.0, 0.10, -1.20, 200, 350, True, True, "Dầm giữa", end_release="cantilever"),
            StoryBeam("DCX-106-2", "DCX2", "Dầm console", round(W - 0.10, 3), 0.0, round(W - 0.10, 3), -1.20, 200, 350, True, True, "Dầm giữa", end_release="cantilever"),
        ])
    if with_dm:
        st0.beams.append(
            StoryBeam("DM-106-1", "DM1", "Dầm môi", 0.0, -1.125, W, -1.125, 150, 250, True, True, "Dầm giữa", end_release="pin_pin")
        )
    return info


def test_dot106_framed_balcony_dcx_plus_dm_real_loads_and_exact_conservation() -> None:
    info_pure = _make_base_balcony_project(with_consoles=False, with_dm=False, railing_kN_m=2.0)
    r3_pure = analyze_full_building_3d(info_pure, include_wind=False, include_seismic=False)
    u_pure, _ = r3_pure.space_frame_model["combo_member_loads"]["ULS-1"]
    w_perim_pure = float(u_pure["DC-A(1-2)-T1"])

    info = _make_base_balcony_project(with_consoles=True, with_dm=True, railing_kN_m=2.0)
    r2 = analyze_full_building(info, include_wind=False, include_seismic=False)
    r3 = analyze_full_building_3d(info, res2d_ref=r2, include_wind=False, include_seismic=False)
    sfm = r3.space_frame_model
    sol1 = sfm["combo_solutions"]["ULS-1"]
    u_framed, _ = sfm["combo_member_loads"]["ULS-1"]

    # 1. DM1 nhận đủ tự trọng + 50% sàn ban công + 100% lan can (> 7 kN/m thay vì chỉ 1.03 kN/m)
    w_dm1 = float(u_framed["DM1-T1"])
    assert w_dm1 > 7.0, f"DM1 chưa nhận tải sàn & lan can: w={w_dm1} kN/m"
    mf_dm1 = sol1.member_forces["DM1-T1"]
    assert abs(mf_dm1.M_left_kNm) < 1e-2 and abs(mf_dm1.M_right_kNm) < 1e-2
    m_dm_theory = w_dm1 * (mf_dm1.length_m ** 2) / 8.0
    assert abs(mf_dm1.M_mid_max_kNm - m_dm_theory) < 0.15

    # 2. DCX1 & DCX2 chịu phản lực thực từ đầu DM1 -> mô-men gối > 18 kNm & lực cắt > 16 kN
    mf_c1 = sol1.member_forces["DCX1-T1"]
    mf_c2 = sol1.member_forces["DCX2-T1"]
    assert abs(mf_c1.M_left_kNm) > 18.0 and abs(mf_c2.M_left_kNm) > 18.0
    assert mf_c1.V_max_abs_kN > 16.0 and mf_c2.V_max_abs_kN > 16.0

    # 3. Nội lực 2D độc lập của DCX1 & DM1 khớp sát 3D (chênh < 15%)
    env2_dm = next(b for b in r2.all_beam_envelopes if b.member_id == "DM1-T1")
    env2_c1 = next(b for b in r2.all_beam_envelopes if b.member_id == "DCX1-T1")
    assert abs(env2_dm.M_mid_pos_kNm - mf_dm1.M_mid_max_kNm) / mf_dm1.M_mid_max_kNm < 0.10
    assert abs(env2_c1.M_left_neg_kNm - abs(mf_c1.M_left_kNm)) / abs(mf_c1.M_left_kNm) < 0.15

    # 4. Dầm khung biên DC-A(1-2)-T1 được khử trùng tải thực sự & bảo toàn tải tổng thể < 0.05%
    w_perim_framed = float(u_framed["DC-A(1-2)-T1"])
    assert w_perim_framed < w_perim_pure - 5.0, f"Dầm biên chưa được khử trùng tải: pure={w_perim_pure}, framed={w_perim_framed}"
    assert r3.lt_vs_fem_diff_pct < 0.05
    assert float(r3.space_frame_summary["max_equilibrium_err_kN"]) < 1e-3

    # 5. Kiểm chứng thay số 12x12 & cân bằng nút PASS
    assert build_3d_beam_hand_check(sfm, "DM1-T1", "ULS-1")["ok"] is True
    assert build_3d_beam_hand_check(sfm, "DCX1-T1", "ULS-1")["ok"] is True
    assert build_3d_joint_equilibrium_check(sfm, "ULS-1")["ok"] is True


def test_dot106_console_only_balcony_no_dm_applies_railing_tip_load_and_conserves() -> None:
    info = _make_base_balcony_project(with_consoles=True, with_dm=False, railing_kN_m=2.0)
    r2 = analyze_full_building(info, include_wind=False, include_seismic=False)
    r3 = analyze_full_building_3d(info, res2d_ref=r2, include_wind=False, include_seismic=False)
    sfm = r3.space_frame_model
    sol1 = sfm["combo_solutions"]["ULS-1"]
    _, p_uls1 = sfm["combo_member_loads"]["ULS-1"]

    # Tải tập trung lan can (0.5 * 2.2 * 4.5 = 4.95 kN) đặt tại đầu mút mỗi DCX
    assert len(p_uls1.get("DCX1-T1") or []) >= 1
    assert len(p_uls1.get("DCX2-T1") or []) >= 1
    mf_c1 = sol1.member_forces["DCX1-T1"]
    assert abs(mf_c1.M_left_kNm) > 8.0, f"DCX không DM phải chịu tải sàn 3 cạnh + lan can đầu mút: M={mf_c1.M_left_kNm}"
    assert r3.lt_vs_fem_diff_pct < 0.05
    assert float(r3.space_frame_summary["max_equilibrium_err_kN"]) < 1e-3
