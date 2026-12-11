"""Kiểm thử hồi quy Đợt 103A:
1. Ma trận chuyển đổi lệch tâm cứng 3D T_off (Insertion Point / Rigid Offset): bảo toàn đối xứng, sinh đúng mô-men lệch tâm cột M = N*e và xoắn dầm biên T = V*e.
2. Khử tĩnh học 3D (Static Condensation) cho End Releases: pin_pin giải phóng tuyệt đối M=0 (M_mid = wL²/8, V = wL/2), semi_fixed giữ bán ngàm đối xứng.
3. Check Model phát hiện bước nhảy tim dầm biên (CHK-ECC-BM-STEP: 350x400 ↔ 200x350) & lệch tim dầm-cột (CHK-ECC-BM-COL), không báo lỗi giả trên khung đồng đều 200mm.
4. Frontend `cad_osnap_tools.js` giữ dầm lưới trục thẳng hàng trực giao (không bẻ xéo theo tâm cột lệch biên) và vẽ Rigid Offset + ẩn hộp đỏ 100 trên dầm console vẽ tay.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from core.analysis.eccentricity_and_release_3d import (
    apply_rigid_offset_3d,
    build_rigid_offset_transform_3d,
    condense_local_stiffness_and_fef_3d,
    resolve_release_dofs_from_mode,
)
from core.analysis.space_frame_solver_3d import _fixed_end_udl_local_3d, _local_stiffness_3d
from core.geometry.cad_model_checker import check_story_cad_model
from models.project_model import ProjectInfo

ROOT = Path(__file__).resolve().parent.parent


def test_dot103a_rigid_offset_transform_column_moment_and_beam_torsion() -> None:
    T_col = build_rigid_offset_transform_3d(ecc_i_m=(0.10, 0.0, 0.0), ecc_j_m=(0.10, 0.0, 0.0))
    f_phys_top = np.zeros(12, dtype=float)
    f_phys_top[8] = -500.0
    f_joint = T_col.T @ f_phys_top
    assert abs(f_joint[8] - (-500.0)) < 1e-9
    assert abs(f_joint[10] - 50.0) < 1e-9

    T_bm = build_rigid_offset_transform_3d(ecc_i_m=(0.0, 0.075, 0.0), ecc_j_m=(0.0, 0.075, 0.0))
    f_bm_phys = np.zeros(12, dtype=float)
    f_bm_phys[2] = 40.0
    f_bm_j = T_bm.T @ f_bm_phys
    assert abs(f_bm_j[3] - 3.0) < 1e-9

    k_loc = _local_stiffness_3d(3e7, 1.25e7, 0.08, 1.07e-3, 2.67e-4, 5.0e-4, 4.5)
    f_fix = _fixed_end_udl_local_3d(20.0, 4.5)
    k_j, f_j, _ = apply_rigid_offset_3d(k_loc, f_fix, (0.0, 0.075, 0.0), (0.0, 0.075, 0.0))
    assert np.allclose(k_j, k_j.T, atol=1e-7)
    assert abs(f_j[3] - (0.075 * 20.0 * 4.5 / 2.0)) < 1e-6


def test_dot103a_static_condensation_pin_pin_and_semi_fixed() -> None:
    L, w = 4.0, 24.0
    k_loc = _local_stiffness_3d(3e7, 1.25e7, 0.07, 7.14e-4, 2.33e-4, 4.0e-4, L)
    f_fix = _fixed_end_udl_local_3d(w, L)

    rel_dofs, alpha_pin = resolve_release_dofs_from_mode("pin_pin")
    k_pin, f_pin = condense_local_stiffness_and_fef_3d(k_loc, f_fix, rel_dofs, alpha_pin)
    assert np.allclose(k_pin, k_pin.T, atol=1e-7)
    assert abs(f_pin[4]) < 1e-9 and abs(f_pin[10]) < 1e-9
    assert abs(f_pin[2] - w * L / 2.0) < 1e-6 and abs(f_pin[8] - w * L / 2.0) < 1e-6
    assert abs(k_pin[4, 4]) < 1e-9 and abs(k_pin[10, 10]) < 1e-9

    rel_sf, alpha_sf = resolve_release_dofs_from_mode("semi_fixed")
    k_sf, f_sf = condense_local_stiffness_and_fef_3d(k_loc, f_fix, rel_sf, alpha_sf)
    assert np.allclose(k_sf, k_sf.T, atol=1e-7)
    expected_m_sf = 0.5 * (w * L * L / 12.0)
    assert abs(abs(f_sf[4]) - expected_m_sf) < 1e-5
    assert abs(abs(f_sf[10]) - expected_m_sf) < 1e-5


def test_dot103a_eccentricity_checks_and_orthogonal_frontend_wiring() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()
    chk_std = check_story_cad_model(info, 0)
    codes_std = {it["code"] for it in chk_std["issues"]}
    assert "CHK-ECC-BM-STEP" not in codes_std
    assert "CHK-ECC-BM-COL" not in codes_std

    st0 = info.stories[0]
    # 1. Dầm biên trục 1 đổi sang b=350 (kề BY-1-0 b=200) -> bước nhảy tim 75mm => CHK-ECC-BM-STEP
    b_target = next(b for b in st0.beams if b.beam_id == "BY-1-1")
    b_target.b_mm = 350
    b_target.h_mm = 400
    # 2. Dầm biên trục A đổi sang b=350 (cột 200x300 có cạnh 200 dọc Y -> tâm cột y=100mm, tim dầm y=175mm, lệch 75mm > 65mm) => CHK-ECC-BM-COL
    bx_front = next(b for b in st0.beams if b.beam_id == "BX-A-0")
    bx_front.b_mm = 350
    bx_front.h_mm = 400
    chk_step = check_story_cad_model(info, 0)
    codes_step = {it["code"] for it in chk_step["issues"]}
    assert "CHK-ECC-BM-STEP" in codes_step
    assert "CHK-ECC-BM-COL" in codes_step
    assert chk_step["fem_mode_advice"] == "3D_RECOMMENDED"

    osnap_js = (ROOT / "ui/components/struct_cad_editor/frontend/cad_osnap_tools.js").read_text(encoding="utf-8")
    beam_js = (ROOT / "ui/components/struct_cad_editor/frontend/layer_beams.js").read_text(encoding="utf-8")
    for tok in ("alignSecLineToGrid", "fem-col-rigid-offset", "fem-col-phys-center", "CHK-ECC-BM-STEP", "CHK-ECC-BM-COL"):
        assert tok in osnap_js, f"Thiếu '{tok}' trong cad_osnap_tools.js"
    assert "isOutsideFootprint" in beam_js
